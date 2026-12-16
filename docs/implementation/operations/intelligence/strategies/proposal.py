"""Optional model input and projection. The offline study never calls a provider."""

from __future__ import annotations

from librsi import Goal, ReasoningRequest, ReasoningResult, TargetRef, TargetSnapshot


def request(design: dict) -> ReasoningRequest:
    target = TargetRef(target_id="synthetic-batch", kind="process")
    snapshot = TargetSnapshot(
        target=target,
        revision="metered-study-v1",
        state={
            key: design[key]
            for key in (
                "hints",
                "cutoffs",
                "floor",
                "uses",
                "overhead",
                "ordinary_setup",
                "breach_loss",
                "verification_cost",
            )
        }
        | {"model_fee": design["routes"]["model"]["fee"]},
    )
    goal = Goal(statement="Reduce the expected guarded batch bill", target=target)
    refs = (goal.ref, snapshot.ref)
    return ReasoningRequest(
        request_id="metered-policy-v1",
        kind="intervention-generation",
        instruction=(
            "Make a single numerical proposal using only the supplied data. Use no tools. "
            "For each difficulty hint in order pick one allowed forwarding cutoff k. "
            "The cheap first pass costs 3 per request on all 1000, plus 12 for each of "
            "k full calls. Direct costs 12000 per batch. The first D requests would "
            "be wrong, and forwarding the first k leaves max(0,D-k) errors. D is the hint "
            "plus a fixed job bias between -23 and 14 and independent batch noise "
            "between -20 and 20. Assume uniform for both. Reject if any of three test "
            "batches has fewer than floor correct. If accepted, pay setup once and "
            "overhead per use, then credit the gross saving across uses unless any "
            "of five later batches violates the floor. In that case credit no saving "
            "and charge breach_loss once. Model and verification charges are fixed. "
            "Maximize expected net saving. Return exactly one intervention with kind "
            "'cutoffs' and specification equal to an object with only the field "
            "'forwarded', a list of three allowed integers in hint order. Use empty "
            "objects for rationale and expected_effects. No commentary."
        ),
        input_refs=refs,
        lineage=refs,
        target_snapshot=snapshot,
    )


def project(design: dict, result: ReasoningResult) -> list[int]:
    """A provider has no authority over the menu, measurements or decisions."""
    if result.request != request(design):
        raise ValueError("Proposal belongs to another assignment")
    (item,) = result.content["interventions"]
    spec = item["specification"]
    if item["kind"] != "cutoffs" or set(spec) != {"forwarded"}:
        raise ValueError("Unexpected action")
    values = spec["forwarded"]
    if (
        not isinstance(values, (tuple, list))
        or len(values) != len(design["hints"])
        or any(type(v) is not int or v not in design["cutoffs"] for v in values)
    ):
        raise ValueError("Invalid cutoff table")
    return list(values)


def main() -> None:
    """Export one synthetic prompt or validate one response. No credentials or transport."""
    import argparse
    import hashlib
    import json
    import sys
    from pathlib import Path

    from librsi.reasoning.prompt import reasoning_prompt, reasoning_result_from_text

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prompt", "project"))
    args = parser.parse_args()
    design = json.loads(Path(__file__).with_name("design-v1.json").read_bytes())
    job = request(design)
    prompt = reasoning_prompt(job).encode()
    if args.action == "prompt":
        sys.stdout.buffer.write(prompt)
    else:
        reply = reasoning_result_from_text(job, sys.stdin.buffer.read(2 * 1024 * 1024 + 1).decode())
        print(
            json.dumps(
                {
                    "schema": "librsi.metered.proposal/v1",
                    "source": "unverified-response",
                    "prompt_sha256": hashlib.sha256(prompt).hexdigest(),
                    "forwarded": project(design, reply),
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
