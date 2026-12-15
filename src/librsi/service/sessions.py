"""The shared, JSON-only boundary for operator-registered improvement sessions."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from ..errors import RSICapabilityError
from ..identity import canonical_json, digest
from ..protocol import response_document
from .autonomous import _identifier

if TYPE_CHECKING:
    from ..sessions.host import Host

SESSION_OPERATIONS = ("plan", "start", "status", "report", "pause", "resume", "cancel")
_READ = {"plan", "status", "report"}
# Arbitrary adapter metadata is for the operator on the Python host only.
_PRIVATE = {"preparation", "notes", "evidence", "rows", "payload", "labels", "observations"}
_PARAMETERS = {
    ("active",),
    ("baseline",),
    ("recommended",),
    ("diff",),
    ("frontier",),
    ("rounds", "config"),
    ("scope", "space"),
    ("scope", "expanded"),
}
_METERS = (
    {
        (name,)
        for name in (
            "caps",
            "remaining",
            "reserved",
            "reserve",
            "available",
            "spent",
            "first_hit_usage",
        )
    }
    | {
        ("projected_cost", "minimum"),
        ("projected_cost", "maximum"),
        ("resolution", "opening", "minimum"),
        ("resolution", "opening", "reserve"),
        ("rounds", "quote"),
        ("rounds", "confirmation_cost"),
        ("rounds", "exploration", "quote"),
        ("receipts", "actual"),
        ("receipts", "maximum"),
        ("receipts", "minimum"),
    }
    | {
        ("projected_cost", "routes", name)
        for name in ("reserve", "minimum", "period_need", "search_cost", "confirmation_cost")
    }
)


def _public_field(path: tuple[str, ...], key: str, value: Any) -> bool:
    """Separate registered names from private fields with the same spelling."""
    if key not in _PRIVATE:
        return True
    if path[:1] == ("plan",):
        path = path[1:]
    if path in _PARAMETERS or (path[:1] == ("scope",) and path[-1] == "when"):
        return True
    if (
        path
        and path[0] in {"best", "audit", "audits", "rounds", "monitoring"}
        and path[-1] == "metrics"
    ):
        return True
    if path == ("goal", "weights"):
        return True
    if path in _METERS:
        return type(value) in (int, float)
    return False


def _view(value: Any, role: str, path: tuple[str, ...] = ()) -> Any:
    if isinstance(value, Mapping):
        return {
            k: _view(v, role, (*path, k))
            for k, v in value.items()
            if _public_field(path, k, v)
            and (role != "read" or k not in {"checkpoint", "approval_id"})
        }
    if isinstance(value, (tuple, list)):
        return [_view(v, role, path) for v in value]
    return value


def _resources(values: Mapping[str, float]) -> str:
    return ", ".join(
        f"${v:g}" if k == "dollars" else f"{v:g} {k.replace('_', ' ')}" for k, v in values.items()
    )


def _goal_lines(goal: Mapping[str, Any]) -> list[str]:
    lines = []
    populations = set()
    for item in goal.get("criteria", ()):
        metric, target = item["metric"], item["target"]
        if metric["population"] not in populations:
            populations.add(metric["population"])
            lines.append(f"Population for {metric['key']} is {metric['population']}.")
        quantity = f"{metric['aggregation']} {metric['key']} ({metric['unit']})"
        if item["scope"] == "case":
            quantity += " on every case"
        elif item["scope"] == "subgroup":
            quantity += f" for subgroup {item['subgroup']}"
        direction = metric["direction"].capitalize()
        if target is not None:
            if item["role"] == "constraint":
                direction = "Require a " + (
                    "gain in" if direction == "Maximize" else "reduction in"
                )
            if item["kind"] == "relative":
                lines.append(
                    f"{direction} {quantity} by at least {100 * target:g}% relative to baseline."
                )
            elif item["kind"] == "level":
                side = "at least" if metric["direction"] == "maximize" else "at most"
                lines.append(f"Require {quantity} to reach {side} {target:g}.")
            else:
                lines.append(f"{direction} {quantity} by at least {target:g}.")
        elif item["role"] != "constraint":
            lines.append(f"{direction} {quantity}.")
        if item["tolerance"] is not None:
            lines.append(
                f"Protect {quantity} with a regression tolerance of {item['tolerance']:g}."
            )
        nulls = "count as zero" if metric["missing"] == "zero" else "invalidate the measurement"
        lines.append(
            f"{metric['key']} uses {metric['formula']} against {metric['reference']}. "
            f"Null values {nulls}."
        )
    if goal.get("priorities"):
        lines.append(
            f"Compare outcomes in order of priority, starting with {', then '.join(goal['priorities'])}."
        )
    elif goal.get("weights"):
        lines.append(f"Use normalized utility with weights {canonical_json(goal['weights'])}.")
    elif goal.get("optimize"):
        lines.append(f"Optimize {goal['optimize']} among eligible candidates.")
    elif sum(item["role"] == "objective" for item in goal.get("criteria", ())) > 1:
        lines.append("Present unresolved trade-offs for review.")
    return lines


def _exploration(document: Mapping[str, Any]) -> list[str]:
    plan = document.get("projected_cost", {}).get("exploration")
    if plan:
        size = plan["space_size"]
        return [
            f"The proposed grant includes ${plan['reserve']:g} for up to "
            f"{plan['max_probes']} exploration probes. Each needs at least "
            f"${plan['minimum_probe']:g} including its checks.",
            "The number of eligible alternatives is unknown."
            if size is None
            else f"There are {size} eligible alternatives to the initial configuration.",
            "Continuing after the probe limit requires a new decision.",
        ]
    usage = document.get("exploration")
    if not usage:
        return []
    coverage = usage["coverage"]
    count = coverage["tested"]
    size = coverage["size"]
    lines = [
        f"Exploration used {usage['probes']} of {usage['max_probes']} probes and "
        f"${usage['spent']:g} of its ${usage['reserve']:g} limit within the grant.",
        f"Tested {count} distinct alternatives. The size of the search space is unknown."
        if size is None
        else f"Tested {count} of {size} distinct alternatives to the baseline.",
    ]
    if usage["reserved"]:
        lines.append(f"An unsettled probe holds up to ${usage['reserved']:g}.")
    if usage["held"]:
        lines.append(f"Ordinary work preserves ${usage['held']:g} for additional probes.")
    probes = [r for r in document.get("rounds", ()) if r.get("strategy") == "probe"]
    if probes:
        latest = probes[-1]
        selection = latest["exploration"]
        selected = selection["selected"]
        reasons = ", ".join(s.replace("_", " ") for s in selection["reasons"])
        detail = f"Round {latest['index'] + 1} used {latest['method']}."
        if latest["index"]:
            detail += (
                f" The normalized distance from the nearest prior attempt "
                f"was {selected['distance']:.3g}."
            )
        lines.append(
            f"{detail} The probe limit for that sequence was {selection['patience']} "
            f"based on {reasons}."
        )
    delayed = (document.get("forecast") or {}).get("delayed")
    if delayed:
        lines.append(
            f"Delayed recoveries observed in comparable development data total "
            f"{delayed['recoveries']}. The current quiet spell spans "
            f"{delayed['quiet_windows']} complete spending intervals."
        )
        if delayed["status"] == "estimated":
            low, high = delayed["probability_interval"]
            lines.append(
                f"Across {delayed['matches']} comparable gaps, the estimated chance of "
                f"a useful development gain next is {delayed['probability']:.1%} "
                f"with interval [{low:.1%}, {high:.1%}]."
            )
        else:
            reason = delayed["reason"].replace("_", " ")
            lines.append(f"No reliable delayed-gain probability is available ({reason}).")
    if usage["requires_approval"]:
        lines.append("Spending is paused. Unused grant balances do not authorize further work.")
    elif usage["after_review"]:
        lines.append("The approved continuation does not renew the automatic probe limit.")
    return lines


def _returns(document: Mapping[str, Any]) -> list[str]:
    lines = []
    forecast = document.get("forecast") or {}
    decision = document.get("decision") or {}
    unit = document.get("progress_unit", "primary metric units")
    if decision.get("rationale"):
        lines.append(decision["rationale"])
    plateau = decision.get("plateau", {})
    for check in plateau.get("checks", ()):
        lines.append(
            f"Round {check['round']} had a predicted upper gain of {check['upper']:.5g} "
            f"against a useful minimum of {plateau['minimum']:g} in {unit}."
        )
    ceiling = forecast.get("ceiling")
    if ceiling:
        lines.append(
            f"Conditional total gain from baseline is estimated at {ceiling['gain']:.5g} "
            f"with interval [{ceiling['lower']:.5g}, {ceiling['upper']:.5g}] in {unit}."
        )
    elif forecast.get("ceiling_message"):
        lines.append(forecast["ceiling_message"])
    if forecast.get("bound") is not None:
        lines.append(f"The physical limit on total gain is {forecast['bound']:g} in {unit}.")
    if document.get("expired"):
        lines.append("This authorization has expired. Further spending needs a new plan.")
        return lines
    if document.get("status") == "paused":
        scope = (document.get("discovery") or {}).get("scope_review")
        if scope:
            lines.append(
                f"The owner must review the {scope['space']['level']} change for "
                f"{scope['method']} under plan {scope['plan']}. The budget stays fixed."
            )
            lines.extend(
                (
                    f"Risks include {', '.join(scope['risks'])}.",
                    f"Required checks include {', '.join(scope['checks'])}.",
                    f"Alternatives include {', '.join(scope['alternatives'])}.",
                    f"The proposed action costs {_resources(scope['cost']) or 'zero'}. "
                    f"The final reserve is {_resources(scope['final_reserve']) or 'zero'}.",
                    "Rejecting expansion can still use the existing reserve for a final audit.",
                )
            )
            if document.get("checkpoint"):
                lines.append(f"Use review_scope at checkpoint {document['checkpoint']}.")
            return lines
        for quote in document.get("options", ()):
            funding = "funded" if quote["funded"] else "unfunded"
            option = f"The ${quote['price']:g} option is {funding}."
            if document.get("exploration") and quote["price"]:
                option = (
                    f"The ${quote['price']:g} option fits the grant if approved."
                    if quote["funded"]
                    else f"The ${quote['price']:g} option is unavailable."
                )
            if quote.get("mandatory_cost"):
                option += (
                    f" This would cost ${quote['total_to_authorize']:g} including "
                    f"${quote['mandatory_cost']:g} for required checks."
                )
            if quote["status"] == "estimated":
                option += (
                    f" Forecast gain is {quote['gain']:.5g} with interval "
                    f"[{quote['lower']:.5g}, {quote['upper']:.5g}] in {unit}."
                )
            elif quote["price"]:
                option += " No reliable forecast is available at this price."
            if quote.get("net") is not None and quote["price"]:
                option += f" Expected net value is ${quote['net']:.5g}."
            lines.append(option)
        if document.get("checkpoint"):
            lines.append(
                f"Resume only with explicit approval at checkpoint {document['checkpoint']}."
            )
    return lines


def _measurements(document: Mapping[str, Any]) -> list[str]:
    lines = []
    for name, row in document["best"]["metrics"].items():
        interval = "No gain interval is available."
        if row.get("lower") is not None and row.get("upper") is not None:
            interval = f"The {row['method']} gain interval is [{row['lower']:g}, {row['upper']:g}]."
        lines.append(
            f"{name} changed from {row['baseline']:g} to {row['candidate']:g} {row['unit']} "
            f"over {row['count']} observations in {row['n']} independent groups. {interval}"
        )
        if row["unit"] in {"fraction", "rate", "probability"}:
            gain = f"The gain is {100 * row['gain']:g} percentage points"
            if row["relative"] is not None:
                gain += f" or {100 * row['relative']:g}% relative to baseline"
            lines.append(gain + ".")
        if row["kind"] == "relative" and row["relative_interval"] is not None:
            low, high = row["relative_interval"]
            lines.append(f"The relative gain interval is [{100 * low:g}%, {100 * high:g}%].")
        if row["role"] == "constraint":
            result = "passed" if row["feasible"] else "remains unverified"
            lines.append(f"The protection for {name} {result}.")
    cost = document.get("operating_cost") or {}
    if cost.get("verified"):
        verified = cost["verified"]
        lines.append(
            f"Operating cost per use changed from {verified['baseline']:g} to "
            f"{verified['candidate']:g} {cost['unit']}."
        )
    return lines


def _summary(document: Mapping[str, Any]) -> str:
    lines = [f"Session status is {document['status']}."]
    if document.get("reason"):
        lines.append(f"The decision was {document['reason'].replace('_', ' ')}.")
    if document.get("evidence_warning"):
        lines.append(document["evidence_warning"])
    contract = document.get("plan", document)
    lines.extend(_goal_lines(contract.get("goal") or {}))
    if contract.get("caps"):
        lines.append(f"The grant limits are {_resources(contract['caps'])}.")
    if contract.get("reserve"):
        lines.append(f"Independent checks require {_resources(contract['reserve'])}.")
    opening = contract.get("resolution", {}).get("opening")
    if opening:
        lines.append(
            f"The least expensive opening route with the required forecasts needs "
            f"{_resources(opening['minimum'])}, including {_resources(opening['reserve']) or 'zero'} for checks."
        )
    policy = contract.get("policy") or {}
    if policy.get("min_gain") is not None:
        lines.append(
            f"The useful gain for another ${policy['increment']:g} is {policy['min_gain']:g}. "
            f"Review requires at least {policy['min_observations']} observations and "
            f"{policy['patience']} consecutive low forecasts."
        )
    if document.get("spent"):
        lines.append(
            f"Spent {_resources(document['spent'])} with {_resources(document['remaining'])} remaining."
        )
    lines.extend(_exploration(document))
    if document.get("best"):
        lines.extend(_measurements(document))
        lines.append(f"The recommended configuration is {canonical_json(document['recommended'])}.")
    if document.get("target_met"):
        lines.append(
            f"The target first qualified in round {document['first_hit_round']} after {_resources(document['first_hit_usage'])}."
        )
    elif document.get("target_met") is False:
        lines.append("The requested target remains unconfirmed.")
    if document.get("diff"):
        lines.append(f"Changes from baseline are {canonical_json(document['diff'])}.")
    if document.get("audit"):
        lines.append(
            "The independent audit supported the result."
            if document.get("audit_supported")
            else "The independent audit did not establish the target."
        )
        if "live_claim" in document:
            lines.append(
                "Independent outcomes support improvement on the audited live service panel."
                if document["live_claim"]
                else "This report makes no claim of live service improvement."
            )
    if document.get("recommendation_current") is False:
        lines.append("Monitoring no longer supports this recommendation.")
    if document.get("rounds"):
        qualified = sum(row["qualified"] for row in document["rounds"])
        lines.append(
            f"{qualified} of {len(document['rounds'])} attempts passed both independent checks."
        )
    if "active" in document:
        lines.append(f"The active configuration is {canonical_json(document['active'])}.")
        for version in ("active", "recommended", "baseline"):
            if identity := document.get(version + "_version"):
                lines.append(f"The {version} version is {identity}.")
        application = (document.get("discovery") or {}).get("application")
        if application:
            lines.append(
                f"The local application status is {application['status'].replace('_', ' ')}."
            )
        elif document.get("mode") == "recommend":
            lines.append("Only a recommendation was authorized.")
    if document.get("exploratory"):
        lines.append("Results are exploratory because direct qualification is unavailable.")
    lines.extend(_returns(document))
    lines.extend(document.get("questions", ()))
    return "\n".join(lines)


def _public_result(result: Mapping[str, Any], role: str) -> dict[str, Any]:
    """Use one disclosure policy for public Python reports and registered transports."""
    data = _view(result, role)
    data["summary"] = _summary(data)
    return data


class RegisteredSessions:
    """Only trusted startup code can supply a Host or choose a profile path."""

    def __init__(self, directory: str | Path, hosts: Mapping[str, Host]):
        from ..sessions.host import Host

        if not hosts or any(type(host) is not Host for host in hosts.values()):
            raise TypeError("register at least one trusted session host")
        if any(host.discovery is not None for host in hosts.values()):
            raise ValueError("register discovery hosts via discovery_targets")
        self._hosts = MappingProxyType({_identifier(key): host for key, host in hosts.items()})
        self._directory = Path(directory).expanduser()

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._hosts))

    def request(
        self,
        operation: str,
        name: str,
        payload: Mapping[str, Any],
        *,
        role: str = "read",
    ) -> dict[str, Any]:
        from ..sessions.controller import Sessions, continuation_amount
        from ..sessions.planning import Request

        if operation not in SESSION_OPERATIONS:
            raise ValueError("unsupported session operation")
        if role not in ("read", "mutate", "apply") or (role == "read" and operation not in _READ):
            raise PermissionError("insufficient session authority")
        if _identifier(name) not in self._hosts:
            raise KeyError("unknown session binding")
        host = self._hosts[name]
        expected = {"session_id"} if operation != "plan" else set()
        if operation in ("plan", "start"):
            expected.add("request")
        if operation == "resume":
            expected.update({"checkpoint", "approval_id", "amount"})
        if not isinstance(payload, Mapping) or set(payload) != expected:
            raise ValueError(f"expected session fields {', '.join(sorted(expected))}")
        sid = _identifier(payload["session_id"]) if "session_id" in payload else None
        request = None
        if "request" in payload:
            try:
                request = Request.from_dict(payload["request"])
            except Exception as error:
                raise ValueError("invalid session request") from error
            if (
                any(k not in host.caps or v > host.caps[k] for k, v in (request.caps or {}).items())
                or (request.policy is not None and request.policy != host.policy)
                or (request.mode != "recommend" and (role != "apply" or not host.allow_adoption))
            ):
                raise PermissionError("session request exceeds the registered grant")
        if operation == "resume":
            _identifier(payload["approval_id"])
            _identifier(payload["checkpoint"])
            value = payload["amount"]
            continuation_amount(value)

        try:
            with Sessions(self._directory / digest(name), host) as controller:
                if operation == "plan":
                    assert request is not None
                    result = controller.plan(request)
                else:
                    assert sid is not None
                    if operation == "start":
                        assert request is not None
                        result = controller.start(sid, request)
                    elif operation == "resume":
                        self._may_continue(controller.status(sid), role)
                        result = controller.resume(
                            sid, payload["checkpoint"], payload["approval_id"], value
                        )
                    elif operation == "pause":
                        result = controller.pause(sid)
                    elif operation == "cancel":
                        result = controller.cancel(sid)
                    elif operation == "report":
                        result = controller.report(sid)
                    else:
                        result = controller.status(sid)
            data = _public_result(result, role)
        except _RequiresApplication:
            raise PermissionError("continuation needs application authority") from None
        except Exception as error:
            # A callback, validator, or database error may contain held-out labels.
            raise RSICapabilityError(
                "session operation failed, inspect the host profile"
            ) from error
        return response_document(f"session.{operation}", run_id=sid, data=data)

    @staticmethod
    def _may_continue(status: Mapping[str, Any], role: str) -> None:
        if role != "apply" and status.get("mode") != "recommend":
            raise _RequiresApplication


class _RequiresApplication(Exception):
    pass
