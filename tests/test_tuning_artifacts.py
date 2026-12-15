"""AR1 uses fabricated inputs for execution and only saved measurements for replay."""

from __future__ import annotations

import hashlib
import io
import json
import tarfile
from collections import Counter
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from benchmarks.applications import artifacts as ar
from librsi.identity import digest


def _tar(items: list[tuple[str, bytes]]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        for path, payload in items:
            member = tarfile.TarInfo(path)
            member.size = len(payload)
            archive.addfile(member, io.BytesIO(payload))
    return buffer.getvalue()


def test_roster_is_disjoint_and_archive_rejects_changes() -> None:
    layout = ar._layout()
    assert len(layout) == 81
    assert Counter(layout.values()) == Counter(
        {(stage, role): 9 for stage in ar._STAGES for role in ar._STRATA}
    )
    assert len({p.split("/")[-2] for p in layout}) == 27
    roster = {"a/code": ("development", "init")}
    member = ("a/code", b"sample")
    [source] = ar._members(_tar([member]), roster)
    assert source.data == member[1] and member[1].decode() not in repr(source)
    for invalid in ([], [member, member], [("other", b"text")], [("a/code", b"")]):
        with pytest.raises(ValueError):
            ar._members(_tar(invalid), roster)
    with pytest.raises(ValueError, match="duplicate"):
        ar._disjoint([source, replace(source, path="b/copy")])
    with pytest.raises(ValueError, match="package"):
        ar._disjoint([source, replace(source, path="a/fresh", stage="final", data=b"other")])


def test_program_tunes_and_charges_the_complete_synthetic_study(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    packages = tuple((f"fake{i}", "m.py", "z.py") for i in range(6))
    monkeypatch.setattr(ar, "_PACKAGES", packages)
    monkeypatch.setattr(ar, "_SOURCE", "fabricated")
    layout = ar._layout()
    sources = [
        ar.Source(
            path,
            stage,
            role,
            f"{index}/".encode() + b"fabricated-payload-only." * (index % 3 + 1) * 800,
        )
        for index, (path, (stage, role)) in enumerate(layout.items())
    ]
    monkeypatch.setattr(ar, "_ROSTER", digest([s.identity() for s in sources]))
    monkeypatch.setattr(
        ar,
        "_STAGES",
        {
            stage: digest([s.identity() for s in sources if s.stage == stage])
            for stage in ar._STAGES
        },
    )
    events: list[str] = []
    native = ar._tune

    def tune(*args: Any) -> dict[str, Any]:
        result = native(*args)
        events.append("sealed")
        return result

    def archive(cmd: list[str], **kwargs: Any) -> SimpleNamespace:
        assert cmd[:6] == [
            "git",
            "--no-replace-objects",
            "archive",
            "--format=tar",
            "fabricated",
            "--",
        ]
        names = cmd[6:]
        group = [s for s in sources if s.path in names]
        assert len(group) == len(names) == 6 and len({s.stage for s in group}) == 1
        events.append(group[0].stage)
        return SimpleNamespace(stdout=_tar([(s.path, s.data) for s in reversed(group)]))

    monkeypatch.setattr(ar, "subprocess", SimpleNamespace(run=archive, PIPE=-1))
    monkeypatch.setattr(ar, "_tune", tune)
    document = ar.run()
    assert events == ["development", "qualification", "sealed", "final"]
    assert "fabricated-payload" not in json.dumps(document)
    tuning = document["tuning"]
    assert tuning["fallback"] == "gzip6"
    assert document["chosen"] == (tuning["selected"] or tuning["fallback"])
    protected = "qualification" in tuning["improvements"]
    assert protected and tuning["selected"] is not None
    calls = 6 * (len(ar._POLICIES) + 2 * protected)
    assert tuning["usage"]["compute_units"] == calls == len(tuning["observations"])
    assert document["all_encodes_and_receives"] == calls + 6 * len(ar._POLICIES) * 3
    assert all("/fake2/" in r["path"] or "/fake5/" in r["path"] for r in document["final"])
    assert all(
        sum(row[k] for row in document["phases"].values()) == value
        for k, value in document["setup"].items()
    )
    assert document["mixes"]["balanced"]["downloads"] == 6
    assert document["mixes"]["largest_hot"]["downloads"] == 24
    assert recheck(document)["control_horizons"] == 54
    document["mixes"]["balanced"]["costs"]["gzip6"]["packet_bytes"] += 1
    with pytest.raises(AssertionError):
        recheck(document)
    with pytest.raises(ValueError, match="pinned"):
        monkeypatch.setitem(ar._STAGES, "final", "changed")
        ar._load("final")


def test_every_codec_requires_one_exact_independently_verified_packet() -> None:
    for size, tag in ((4095, b"G"), (4096, b"X")):
        source = ar.Source("unit/a", "final", "median", b"x" * size)
        assert ar.encode(source.data, policy="page").wire.startswith(tag)
        for policy in ar._POLICIES:
            packet = ar.encode(source.data, policy=policy)
            assert ar.verify(packet.wire, source, source.sha256) == source.sha256
            for bad in (packet.wire[:-1], packet.wire + packet.wire[1:], b"?" + packet.wire[1:]):
                with pytest.raises(ValueError):
                    ar.verify(bad, source, source.sha256)
            with pytest.raises(ValueError):
                ar.verify(packet.wire, source, "incorrect")
            with pytest.raises(ValueError):
                ar.verify(packet.wire, replace(source, data=b"different"), source.sha256)


def test_repeated_panel_requires_complete_consistent_packets_and_times() -> None:
    files = [ar.Source("unit/a", "final", "median", b"small")]
    observations = ar._final(files)
    table = ar._match(files, observations)
    assert len(table) == len(ar._POLICIES)
    for invalid in (observations[:-1], observations + [observations[-1]]):
        with pytest.raises(ValueError, match="missing or repeated"):
            ar._match(files, invalid)
    for fields in (
        dict(encode_ns=-1),
        dict(packet_bytes=99),
        dict(decoded_sha256="wrong"),
        dict(packet_sha256="changed"),
    ):
        with pytest.raises(ValueError, match="timing"):
            ar._match(files, [{**observations[0], **fields}, *observations[1:]])


def test_break_even_charges_publication_decoding_and_study_and_handles_holds() -> None:
    costs = {
        policy: {"packet_bytes": n, "publish_ns": 1000, "receive_ns": 100}
        for policy, n in zip(ar._CONTROLS, (100, 90, 80), strict=True)
    }
    costs["page"] = {"packet_bytes": 75, "publish_ns": 2000, "receive_ns": 100}
    slow = ar._economics(costs, selected="page", setup_ns=19_000, rate=1)
    # At four cycles exactly, the full outlay equals the benefit.
    assert slow["controls"]["xz6"] == {
        "extra_setup_ns": 20_000,
        "saved_per_cycle_ns": 5000,
        "first_profitable_cycle": 5,
    }
    assert slow["horizons"]["1"]["decision"] == "hold"
    assert slow["horizons"]["100"]["decision"] == "conditional"
    assert slow["horizons"]["100"]["opportunity_cost_ns"] == 19_000
    costs["page"]["receive_ns"] = 200
    fast = ar._economics(costs, selected="page", setup_ns=19_000, rate=100)
    assert fast["controls"]["xz6"]["first_profitable_cycle"] is None
    assert fast["horizons"]["100"]["net_vs_direct_ns"]["xz6"] == -25_000
    assert fast["horizons"]["100"]["decision"] == "hold"
    hold = ar._economics(costs, selected=None, setup_ns=123, rate=10)
    assert hold["horizons"]["100"]["net_vs_direct_ns"]["gzip6"] == -123


def test_shifted_downloads_can_reverse_a_byte_winner_without_rebuilding_files() -> None:
    files = [ar.Source(f"unit/{role}", "final", role, role.encode()) for role in ar._STRATA]
    table = {
        (f.path, policy): dict(
            packet_bytes=100, encode_ns=10, encode_cpu_ns=9, receive_ns=5, receive_cpu_ns=4
        )
        for f in files
        for policy in ar._POLICIES
    }
    table["unit/init", "page"]["packet_bytes"] = 104
    table["unit/largest", "page"]["packet_bytes"] = 80
    ordinary = ar._mix(files, table, ar._MIXES["balanced"], selected="page", setup_ns=1)
    shifted = ar._mix(files, table, ar._MIXES["init_hot"], selected="page", setup_ns=1)
    assert ordinary["comparisons"]["gzip6"]["cycle_bytes_saved"] == 16
    assert shifted["comparisons"]["gzip6"]["cycle_bytes_saved"] == -20
    assert shifted["comparisons"]["gzip6"]["files"]["losses"] == 1
    assert ordinary["costs"]["page"]["publish_ns"] == shifted["costs"]["page"]["publish_ns"] == 45
    assert shifted["costs"]["page"]["receive_ns"] == 60
    assert ordinary["cpu_frontier"] == ["page"] and "page" not in shifted["wall_frontier"]


def recheck(report: dict[str, Any]) -> dict[str, Any]:
    """Recompute the receipt from its rows without invoking the runner or a codec."""
    from statistics import fmean, stdev

    from scipy.stats import t  # type: ignore[import-untyped]

    policies = ("gzip6", "gzip1", "gzip9", "bzip9", "xz0", "xz6", "page")
    assert report["source"] == ar._SOURCE and report["protocol"] == "AR1"
    roster = report["roster"]
    assert (
        report["roster_root"]
        == ar._ROSTER
        == digest(
            [
                [r["path"], r["stage"], r["stratum"], r["source_bytes"], r["git_blob"]]
                for r in roster
            ]
        )
    )
    files = {r["path"]: r for r in roster}
    assert len(files) == len(roster) == len({r["sha256"] for r in roster})
    stages: dict[str, list[str]] = {}
    packages: dict[str, str] = {}
    for row in roster:
        stages.setdefault(row["stage"], []).append(row["path"])
        pkg = row["path"].split("/")[-2]
        assert packages.setdefault(pkg, row["stage"]) == row["stage"]

    tuning = report["tuning"]
    native = tuning["observations"]
    selected = tuning["selected"]
    candidate = tuning["candidate"]
    chosen = selected or "gzip6"
    assert chosen == report["chosen"] and tuning["fallback"] == "gzip6"
    totals = {(r["path"], r["policy"]): r["packet_bytes"] for r in native}
    required = {(p, algo) for p in stages["development"] for algo in policies}
    qualification = tuning["improvements"].get("qualification")
    lower = None
    if qualification is not None:
        required.update((p, algo) for p in stages["qualification"] for algo in ("gzip6", candidate))
        development = {
            algo: sum(totals[p, algo] for p in stages["development"]) for algo in policies
        }
        assert development[candidate] == min(development.values())
        grouped: dict[str, list[int]] = {}
        for p in stages["qualification"]:
            grouped.setdefault(p.split("/")[-2], []).append(
                totals[p, "gzip6"] - totals[p, candidate]
            )
        gains = [fmean(v) for v in grouped.values()]
        n = len(gains)
        lower = float(fmean(gains) - t.ppf(0.975, n - 1) * stdev(gains) / n**0.5)
        effect = qualification["metrics"]["packet_bytes"]
        assert effect["lower"] == pytest.approx(lower, abs=1e-8)
        assert effect["n"] == n and sorted(effect["deltas"]) == pytest.approx(sorted(gains))
        assert qualification["accepted"] == (lower >= 1)
        assert selected == (candidate if lower >= 1 else None)
    else:
        assert selected is None
    assert (
        required == totals.keys()
        and len(required) == len(native) == tuning["usage"]["compute_units"]
    )
    final = stages["final"]
    samples = {(r["path"], r["policy"], r["pass"]): r for r in report["final"]}
    assert len(samples) == len(report["final"]) == 3 * len(final) * len(policies)
    for record in (*native, *report["final"]):
        assert record["decoded_sha256"] == files[record["path"]]["sha256"]
        assert len(bytes.fromhex(record["packet_sha256"])) == 32 and record["packet_bytes"] > 1
    assert report["all_encodes_and_receives"] == len(native) + len(samples)
    setup = report["setup"]
    for key, duration in setup.items():
        assert duration == sum(phase[key] for phase in report["phases"].values())
    count = 0
    for mix, hot in (("balanced", None), ("init_hot", "init"), ("largest_hot", "largest")):
        panel = report["mixes"][mix]
        multiplicity = {p: 10 if files[p]["stratum"] == hot else 1 for p in final}
        assert panel["downloads"] == sum(multiplicity.values())
        costs: dict[str, dict[str, int]] = {}
        for algo in policies:
            bill: Counter[str] = Counter()
            for p in final:
                readings = [samples[p, algo, j] for j in range(3)]
                assert len({(r["packet_bytes"], r["packet_sha256"]) for r in readings}) == 1
                bill["packet_bytes"] += readings[0]["packet_bytes"] * multiplicity[p]
                for unit in ("ns", "cpu_ns"):
                    encode = sorted(r["encode_" + unit] for r in readings)[1]
                    receive = sorted(r["receive_" + unit] for r in readings)[1]
                    bill["publish_" + unit] += encode + receive
                    bill["receive_" + unit] += multiplicity[p] * receive
            assert dict(bill) == panel["costs"][algo]
            costs[algo] = dict(bill)
        for speed in (1, 10, 100):
            rates = panel["link_MB_per_second"][str(speed)]
            cycle = {
                a: (v["packet_bytes"] * 1000 // speed) + v["receive_ns"] for a, v in costs.items()
            }
            for control in ("gzip6", "gzip9", "xz6"):
                account = rates["controls"][control]
                payback = account["first_profitable_cycle"]
                outlay = (
                    setup["wall_ns"] + costs[chosen]["publish_ns"] - costs[control]["publish_ns"]
                )
                gain = cycle[control] - cycle[chosen]
                assert (
                    panel["comparisons"][control]["cycle_bytes_saved"]
                    == costs[control]["packet_bytes"] - costs[chosen]["packet_bytes"]
                )
                assert account["extra_setup_ns"] == outlay and account["saved_per_cycle_ns"] == gain
                if gain <= 0:
                    assert payback is None
                else:
                    assert payback * gain > outlay and (
                        payback == 1 or (payback - 1) * gain <= outlay
                    )
                for cycles in (1, 100):
                    result = rates["horizons"][str(cycles)]
                    assert result["net_vs_direct_ns"][control] == cycles * gain - outlay
                    expected = (
                        setup["wall_ns"] + costs[chosen]["publish_ns"] + cycle[chosen] * cycles
                    )
                    assert result["tuned_ns"] == expected
                    assert result["opportunity_cost_ns"] == expected - min(
                        v["publish_ns"] + cycles * cycle[a] for a, v in costs.items()
                    )
                    count += 1
    return {
        "roster_root": ar._ROSTER,
        "native_pairs": len(native),
        "final_pairs": len(samples),
        "qualification_lower": lower,
        "control_horizons": count,
        "chosen": chosen,
    }


def test_archived_ar1_reconciles_every_charge_shift_and_conditional_decision() -> None:
    archive = (
        Path(__file__).parents[1] / "docs/implementation/audit/evidence/artifact-application.json"
    )
    raw = archive.read_bytes()
    assert (
        hashlib.sha256(raw).hexdigest()
        == "d05636e5f3e1e8b2677e50bbb398c4d399384afae50457e29a5a62ad89090609"
    )
    report = json.loads(raw)
    checked = recheck(report)
    assert checked["native_pairs"] == 243 and checked["final_pairs"] == 567
    assert checked["control_horizons"] == 54 and checked["chosen"] == "bzip9"
    assert checked["qualification_lower"] == pytest.approx(86.33298532113983)
    assert report["tuning"]["usage"]["evaluations"] == 9
    assert report["tuning"]["disposition"] == "qualified"
    assert sum(f["source_bytes"] for f in report["roster"]) == 920_553
    assert len({f["git_blob"] for f in report["roster"]}) == 81
    files = {f["path"]: f for f in report["roster"] if f["stage"] == "final"}
    assert len(files) == 27 and sum(f["source_bytes"] for f in files.values()) == 361_912
    packets = {(r["path"], r["policy"]): r for r in report["final"] if r["pass"] == 0}
    for path, file in files.items():
        codec = "gzip9" if file["source_bytes"] < 4096 else "xz6"
        assert packets[path, "page"]["packet_sha256"] == packets[path, codec]["packet_sha256"]
    mixes = report["mixes"]
    for name, hot in (("balanced", None), ("init_hot", "init"), ("largest_hot", "largest")):
        mix = mixes[name]
        for control in ("gzip6", "gzip9", "xz6"):
            effects = mix["comparisons"][control]
            deltas = {
                path: packets[path, control]["packet_bytes"]
                - packets[path, "bzip9"]["packet_bytes"]
                for path in files
            }
            groups: Counter[str] = Counter()
            for path, delta in deltas.items():
                groups[path.split("/")[-2]] += delta * (10 if files[path]["stratum"] == hot else 1)
            assert effects["by_package"] == dict(groups)
            for key, values in (("packages", groups), ("files", deltas)):
                assert effects[key]["wins"] == sum(x > 0 for x in values.values())
                assert effects[key]["ties"] == sum(x == 0 for x in values.values())
                assert effects[key]["losses"] == sum(x < 0 for x in values.values())
                assert (
                    effects[key]["worst_bytes"]
                    == min(values.values())
                    == values[effects[key]["worst"]]
                )
        for frontier, unit in (("cpu_frontier", "cpu_ns"), ("wall_frontier", "ns")):
            points = {
                k: (v["packet_bytes"], v[f"publish_{unit}"], v[f"receive_{unit}"])
                for k, v in mix["costs"].items()
            }
            nondominated = set(points)
            for key, point in points.items():
                for other in points.values():
                    if point != other and all(x <= y for x, y in zip(other, point, strict=True)):
                        nondominated.discard(key)
            assert nondominated == set(mix[frontier])
        for speed, rates in mix["link_MB_per_second"].items():
            for volume, h in rates["horizons"].items():
                assert h["decision"] == "hold" and min(h["net_vs_direct_ns"].values()) <= 0
                direct = {
                    k: r["publish_ns"]
                    + int(volume) * (r["receive_ns"] + r["packet_bytes"] * 1000 // int(speed))
                    for k, r in mix["costs"].items()
                }
                assert direct[h["best_direct_in_hindsight"]] == min(direct.values())
    assert mixes["balanced"]["comparisons"]["gzip6"]["files"]["losses"] == 12
    assert mixes["balanced"]["comparisons"]["gzip6"]["cycle_bytes_saved"] == 6253
    net = mixes["largest_hot"]["link_MB_per_second"]["1"]["horizons"]["100"]["net_vs_direct_ns"]
    assert net["gzip6"] > 0 > net["gzip9"] > net["xz6"]
