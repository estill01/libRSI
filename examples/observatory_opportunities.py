"""Exercise the ordinary host adapter with generated data in a temporary workspace.

Run python -B -m examples.observatory_opportunities from the checkout.
No generated run reaches your ordinary application history.
"""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from librsi.observatory import Observatory
from librsi.observatory.opportunities import submit_opportunity

from .application_opportunities import choose


def main() -> None:
    with TemporaryDirectory() as folder, Observatory(Path(folder)) as owner:
        for index, (target, deny) in enumerate(((None, False), ("uploads", False), (None, True))):
            decision = choose(target=target, deny=deny, start=1000 * (index + 1))
            run_id = submit_opportunity(owner, decision, submission=f"review-{index}")
            saved = owner.wait(run_id, timeout=30)
            if not saved["outcome"]:
                raise RuntimeError("The host comparison stopped")
            evidence = saved["outcome"]["evidence"]["decision"]
            if evidence != {"workflow": "opportunity", **decision.summary().to_dict()}:
                raise AssertionError("Host and operator views differ")
            print(json.dumps(evidence, sort_keys=True))


if __name__ == "__main__":
    main()
