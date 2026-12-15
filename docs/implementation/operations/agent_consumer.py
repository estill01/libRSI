"""Run an admitted investigation and check one receipt across three public interfaces.

Use an installed Python and a new directory. No network, model, server or checkout imports.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import librsi as r
from librsi.observatory import Observatory
from librsi.observatory.native import Native
from librsi.observatory.service import Service as Viewer
from librsi.service import LibRSIService, canonical_record_from_dict

_PRIVATE = "local-only-payload"
_SAMPLES = ({"event": _PRIVATE, "values": [7, 12, 9]}, {"flags": [True, False], "count": 34})
_STYLES: dict[str, dict[str, Any]] = {
    "compact": {"separators": (",", ":")},
    "indented": {"indent": 2},
}
_RUN = "serialization-study"


def check(ok: object, message: str) -> None:
    if not ok:
        raise RuntimeError(message)


def setup() -> tuple[r.TargetAdmission, r.InvestigationRequest]:
    target = r.TargetRef(target_id="event-writer", kind="software")
    snapshot = r.TargetSnapshot(
        target=target, revision="v1", state={"style": "default", "label": _PRIVATE}
    )
    goal = r.Goal(statement="Reduce serialized event bytes", target=target)
    metric = r.Metric(metric_id="bytes", direction="decrease", unit="bytes")
    objective = r.Objective.create(
        objective_id="smaller", metric=metric, semantics="minimize", goal=goal, minimum_effect=1
    )
    baseline = sum(len(json.dumps(row).encode()) for row in _SAMPLES)
    contract = r.EvaluationContract.create(
        contract_id="wire-bytes",
        goal=goal,
        objectives=(objective,),
        baseline=r.Baseline.create(snapshot=snapshot, measurements={"bytes": baseline}),
        stopping_rules=(
            r.StoppingRule(
                rule_id="measure", kind="criteria-sufficient", condition="Count exact UTF-8 bytes"
            ),
        ),
    )
    admission = r.TargetAdmission.create(
        admission_id="writer",
        target_snapshot=snapshot,
        objective=objective,
        evaluation_contract=contract,
        capabilities=(
            r.CapabilityBinding(
                action_kind=r.INVESTIGATION_REASONING_ACTION_KIND,
                family="reasoner",
                posture="external",
            ),
            r.CapabilityBinding(
                action_kind=r.INVESTIGATION_EXPERIMENT_ACTION_KIND,
                family="experimenter",
                posture="external",
            ),
        ),
        application_requirement=r.ApplicationGovernanceRequirement(
            requirement_id="owner",
            authority_record_type="external_application_authority",
            target_snapshot=snapshot,
            governing_refs=(contract.ref,),
            lineage=(snapshot.ref, contract.ref),
        ),
        resource_limits={"max_actions": 4, "max_failures": 4, "max_retries": 0},
    )
    question = r.Question(
        prompt="Which JSON format reduces bytes while preserving values?", target=target
    )
    hypotheses = tuple(
        r.Hypothesis(
            statement=f"Use {style} JSON",
            target=target,
            causal_model={"style": style},
            predictions=({"bytes": "decrease"},),
            source_refs=(question.ref,),
        )
        for style in _STYLES
    )
    return admission, r.InvestigationRequest.for_question(
        investigation_id=_RUN,
        question=question,
        target_snapshot=snapshot,
        initial_hypotheses=hypotheses,
        max_hypotheses=2,
        max_experiments=2,
        max_redesigns_per_hypothesis=0,
    )


def answer(action: r.Action, totals: dict[str, int]) -> r.ActionResult:
    """The external agent owns a fixed design rule and two permitted encoders."""
    if action.kind == r.INVESTIGATION_REASONING_ACTION_KIND:
        request = r.reasoning_request_from_action(action)
        design = r.make_investigation_observation_content(request, measurements=("bytes",))
        return r.make_reasoning_action_result(
            action=action, result=r.ReasoningResult.propose(request=request, content=design)
        )
    check(action.kind == r.INVESTIGATION_EXPERIMENT_ACTION_KIND, "Unregistered operation")
    test = r.investigation_experiment_request_from_action(action)
    hypothesis = test.branch.hypothesis
    style = hypothesis.causal_model["style"]
    observations = []
    for number, row in enumerate(_SAMPLES):
        baseline = len(json.dumps(row).encode())
        encoded = json.dumps(row, **_STYLES[style]).encode()
        check(json.loads(encoded) == row, "Changed event")
        totals[style] = totals.get(style, 0) + len(encoded)
        observations.append(
            r.Evidence(
                evidence_type="support" if len(encoded) < baseline else "counterexample",
                data={"example": number, "before": baseline, "after": len(encoded)},
                subject_refs=(hypothesis.ref,),
                source_refs=(test.experiment.ref,),
                target_snapshot=test.investigation.target_snapshot,
                weight=1.0,
            )
        )
    return r.make_investigation_experiment_result(
        action=action,
        batch=r.InvestigationEvidenceBatch.collected(request=test, evidence=tuple(observations)),
        resource_usage={"evaluations": len(observations)},
    )


def cli(folder: Path, operation: str) -> dict[str, Any]:
    command = [sys.executable, "-IB", "-m", "librsi", "--data-dir", str(folder), operation, _RUN]
    return json.loads(subprocess.run(command, capture_output=True, timeout=30, check=True).stdout)


def run(folder: Path) -> dict[str, Any]:
    folder.mkdir(mode=0o700)
    admission, request = setup()
    with LibRSIService.local(folder) as host:
        host.submit_target(admission)
        started = host.investigate(request, admission_id=admission.admission_id)
        gate = host.run_managed(_RUN, r.ManagedBounds(max_actions=1))
        check(
            gate.stop_reason == "authority-gate" and not gate.executed_action_roots,
            "Unexpected managed dispatch",
        )
    pending = cli(folder, "next")
    check(pending["state_root"] == started["state_root"] == gate.state_root, "Frontier changed")
    check(_PRIVATE in json.dumps(pending["data"]["target_snapshot"]), "Missing privacy probe")
    actions: list[str] = []
    totals: dict[str, int] = {}
    with LibRSIService.local(folder) as host:
        check(host.resume(_RUN)["state_root"] == gate.state_root, "Restart changed the frontier")
        for _ in range(4):
            message = host.next_actions(_RUN)
            if not actions:
                check(message == pending, "CLI saw a different pending action")
            data = message["data"]
            action = canonical_record_from_dict(data["action"], label="action")
            if not isinstance(action, r.Action) or action.root != data["action_root"]:
                raise ValueError("Action mismatch")
            check(
                data["action_root"] not in actions
                and data["capability"] == admission.binding_for(action.kind).to_dict()
                and data["target_snapshot"] == admission.target_snapshot.to_dict(),
                "Unexpected action, route or target",
            )
            actions.append(action.root)
            state = host.submit_result(_RUN, answer(action, totals), authority="external")
        check(state["data"]["terminal"], "Action budget exhausted")
        result = host.get_outcome(_RUN)
    check(cli(folder, "outcome") == result, "CLI outcome differs")
    projection = result["data"]["projection"]
    root = projection["result_root"]
    check(state["data"]["result_root"] == root, "Outcome mismatch")
    with Observatory(folder / "viewer", readonly=True) as station:
        viewer = Viewer(station, native=Native(folder))
        (journal,) = viewer.resources("native")["journals"]
        history = viewer.read(journal["id"])
        initial = viewer.read(journal["id"], through=1, revision=history["revision"])
        check(initial["outcome"] is None and root not in json.dumps(initial), "Early outcome")
        try:
            viewer.control(journal["id"], {"action": "pause"})
        except PermissionError:
            pass
        else:
            raise RuntimeError("Read-only control was accepted")
    outcome = history["outcome"]
    decision = outcome["evidence"]["decision"]
    observed = [
        b["action_root"]
        for event in history["events"]
        if (b := event["evidence"].get("branch")) and b["action_status"] == "succeeded"
    ]
    check(
        observed == actions and decision["result_root"] == root, "Viewer followed different actions"
    )
    check(not outcome["approved"] and not outcome["active"], "Unexpected change authority")
    check(
        _PRIVATE not in json.dumps(history) and _RUN not in json.dumps(history),
        "Private data in history",
    )
    check(
        history["usage"] == {"evaluations": 4}
        and outcome["decision"] == "answered"
        and decision["supported"] == decision["rejected"] == 1,
        "Unexpected experiment count",
    )
    return dict(
        version=r.__version__,
        python=sys.version.split()[0],
        external_schema=pending["$schema"],
        observer_schema=history["schema"],
        managed=gate.stop_reason,
        actions=len(actions),
        state_root=state["state_root"],
        result_root=root,
        projection_root=projection["projection_root"],
        status=outcome["decision"],
        usage=history["usage"],
        supported=decision["supported"],
        rejected=decision["rejected"],
        bytes=dict(default=admission.evaluation_contract.baseline.measurements["bytes"], **totals),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir", type=Path, required=True, help="New local directory for the agent journals"
    )
    print(json.dumps(run(parser.parse_args().data_dir), sort_keys=True))
