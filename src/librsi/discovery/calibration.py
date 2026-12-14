"""Prospective development forecasts, censored follow-up and opportunity loss."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from statistics import fmean

from ..experimental.evidence import _name
from ..experimental.statistics import _number
from ..identity import FrozenMap, digest
from .economics import History, Report, Vector, _amount


def prospect(
    checkpoint: str,
    predictions: dict[str, Report],
    chosen: str,
    *,
    family: str,
    horizon: int,
    regime: str,
) -> Report:
    """Seal every available forecast before acting. Store the seal in the host journal."""
    if type(horizon) is not int or horizon < 1:
        raise ValueError("a forecast needs a positive horizon")
    if chosen != "stop" and chosen not in predictions:
        raise ValueError("choice was not offered")
    offers = {}
    for name, row in predictions.items():
        if name == "stop":
            raise ValueError("stop always retains the incumbent at zero incremental gain")
        gain, width = row.get("gain"), row.get("width")
        offers[_name(name)] = dict(
            kind=_name(row["kind"]),
            gain=None if gain is None else _number(gain),
            width=None if width is None else _amount(width),
        )
    body = dict(
        schema=1,
        checkpoint=_name(checkpoint),
        family=_name(family),
        regime=_name(regime),
        horizon=horizon,
        chosen=chosen,
        predictions=offers,
    )
    return {**body, "seal": digest(body)}


def resolve(intent: Report, outcomes: Vector, *, role: str = "development") -> Report:
    """Attach only measured net development outcomes, including measured failures."""
    if role != "development":
        raise PermissionError("private assessments cannot calibrate proposed actions")
    if digest({k: v for k, v in intent.items() if k != "seal"}) != intent.get("seal"):
        raise ValueError("forecast changed after the decision")
    if outcomes.keys() - intent["predictions"].keys():
        raise ValueError("observation has no matching prospective action")
    known = {k: _number(v) for k, v in outcomes.items()}
    selected = intent["chosen"]
    value = 0.0 if selected == "stop" else known.get(selected)
    regret = None
    if value is not None and len(known) == len(intent["predictions"]):
        best = max([0.0, *known.values()])
        regret = float(Decimal(str(best)) - Decimal(str(value)))
    return dict(
        intent=FrozenMap(intent).to_dict(),
        outcomes={key: known.get(key) for key in intent["predictions"]},
        regret=regret,
    )


def summarize(records: History, *, recent: int = 3) -> Report:
    """Describe selected-action errors. Missing counterfactuals stay unobserved.

    Consecutive non-overlapping windows reveal deteriorating estimates. A
    change of regime starts a new stratum, even on a return to a previous one.
    """
    if type(recent) is not int or recent < 2:
        raise ValueError("a comparison window needs two or more decisions")
    panels: dict[tuple[str, str, int, int], list[Report]] = defaultdict(list)
    epochs: dict[str, tuple[str, int]] = {}
    losses: list[float] = []
    seen = set()
    for row in records:
        item = row["intent"]
        if item["checkpoint"] in seen:
            raise ValueError("checkpoint already measured")
        seen.add(item["checkpoint"])
        actual = row["outcomes"]
        checked = resolve(item, {k: v for k, v in actual.items() if v is not None})
        if checked != row:
            raise ValueError("inconsistent realized opportunity loss")
        if row["regret"] is not None:
            losses.append(row["regret"])
        family, regime = item["family"], item["regime"]
        previous, epoch = epochs.get(family, (regime, 0))
        epoch += int(previous != regime)
        epochs[family] = regime, epoch
        for name, forecast in item["predictions"].items():
            key = family, forecast["kind"], item["horizon"], epoch
            panels[key].append(
                dict(
                    regime=regime, actual=actual[name], selected=name == item["chosen"], **forecast
                )
            )
    strata = []
    for (family, kind, horizon, epoch), rows in panels.items():
        selected = [r for r in rows if r["selected"]]
        paired = [r for r in selected if r["actual"] is not None and r["gain"] is not None]
        errors = [r["actual"] - r["gain"] for r in paired]
        bands = [
            abs(e) <= r["width"]
            for e, r in zip(errors, paired, strict=True)
            if r["width"] is not None
        ]
        drift = False
        if len(errors) >= recent * 2:
            prior, latest = errors[-2 * recent : -recent], errors[-recent:]
            drift = abs(fmean(latest)) > max(map(abs, prior))
        if epoch != epochs[family][1]:
            status = "stale"
        elif len(paired) < recent or len(paired) != len(selected):
            status = "insufficient_evidence"
        elif drift:
            status = "shifted"
        else:
            status = "estimated"
        strata.append(
            dict(
                family=family,
                kind=kind,
                horizon=horizon,
                regime=rows[0]["regime"],
                epoch=epoch,
                status=status,
                offered=len(rows),
                selected=len(selected),
                censored=sum(r["actual"] is None for r in selected),
                unobserved=sum(r["actual"] is None and not r["selected"] for r in rows),
                measured=len(paired),
                bias=fmean(errors) if errors else None,
                coverage=fmean(bands) if bands else None,
                bands=len(bands),
                width=max(map(abs, errors[-recent:])) if status == "estimated" else None,
            )
        )
    return dict(
        strata=strata,
        decisions=len(records),
        observed_regret=len(losses),
        mean_regret=fmean(losses) if losses else None,
        scope="Observed selected development actions only",
    )


def backtest(
    history: History, *, family: str = "default", horizon: int = 1, regime: str = "default"
) -> Report:
    """Read prospective estimates from session intents, isolated from direct evidence."""
    records = []
    prior = Decimal(0)
    previous = None
    for row in history:
        condition = row.get("distribution", regime)
        if previous != condition:
            previous, prior = condition, Decimal(0)
        current = Decimal(str(_number(row["gain"])))
        search = row["search"]
        saved = row.get("intent", {})
        if (
            row.get("role", "development") != "development"
            or search.get("source", "development") != "development"
            or search.get("look") is not None
        ):
            raise PermissionError("expected development measurements")
        if "predictions" in saved:
            intent = prospect(
                saved["id"],
                saved["predictions"],
                saved["chosen"],
                family=family,
                horizon=horizon,
                regime=condition,
            )
            outcomes = {}
            if not search.get("error"):
                if search.get("source") != "development":
                    raise PermissionError("expected development measurements")
                outcomes[saved["chosen"]] = float(current - prior)
            records.append(resolve(intent, outcomes))
        prior = current
    return summarize(records)
