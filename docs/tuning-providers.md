# Tune with replaceable proposal sources

Run [the sensor example](../examples/provider_tuning.py) from the checkout
with libRSI and its base dependencies installed. It uses synthetic readings,
a deterministic model callback and an in-process worker. It needs no
endpoint, credentials or provider extras.

```sh
python examples/provider_tuning.py
```

A sensor currently adds one tick to each raw reading. The host permits
settings from one to five ticks. It keeps four sensors for development and
two for qualification. Each has an independent reference reading. The
host minimizes mean absolute error, so a partial correction earns credit.
The scorer looks up the reference locally. Passing `Case.expected` would
add an exact-match requirement.

## Read the result

Source | Calculation | Proposed setting | Development error
--- | --- | ---: | ---:
Current function | Existing default | 1 | 2.5
Typed knowledge | Reference 73 minus reading 70 on a separate stand | 3 | 1
Worker | Midpoint of the smallest and largest development errors | 4 | 1.5
Offline model | Available setting nearest the smallest development error | 2 | 1.5

The host runs every setting in the table locally. It compares only the
development winner with the baseline on the two held-out sensors. Mean
absolute error falls from two ticks to zero on this small fixture. The
recommendation is `{"setting": 3}`. The active setting stays at one.
These synthetic cases demonstrate the decision rule. They cannot establish
performance on a real sensor population.

## Inspect the controls

`build` registers one strategy with `prepare`. Inspect `trial.plan` before
`trial.run()`. Planning makes no provider calls. The strategy requests
one proposal per source, in order, and validates each against the same
menu. A duplicate, noninteger, unknown setting or extra field stops the
run. A provider cannot supply an approval or increase the host budget.

* **Knowledge.** A portable `Knowledge` graph computes an offset and
  checks that the sensor reads low. The host requires current observations
  with matching units, definitions and calibration revision. A clear receipt
  supports the arithmetic only.
* **Worker.** `RemoteCoordinator` sends JSON requests to `handle_worker`
  in the same process. The worker receives four development residuals.
  Its `ExperimentQueue` permits one attempt on one investigation with one
  evaluation, one compute unit and zero model calls, tokens or spend.
  The host validates the returned setting even after queue success.
* **Model.** `Model.complete` receives only the remaining allowed settings
  and development residuals. The host reserves one call, eight tokens and
  USD 0.002 before dispatch. The offline reply reports four tokens and
  USD 0.001. These figures are illustrative and there is no external spend.
  An omitted bill uses the declared maximum.

The host allows six evaluations, covering four development configurations
and two qualification configurations. Twenty local measurements plus one
unit for the graph and one for worker dispatch use 22 compute units. The
queue separately accounts for that worker attempt. Reopening the same
queue with the same job reuses its receipt and saves the dispatch unit.
Inspect `recommendation.result.experiments` for proposal provenance.

## Try rejection without a model

Run this from the checkout in the same environment. Both held-out sensors
now favor the current setting.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from examples.provider_tuning import Providers, build

with TemporaryDirectory() as directory:
    sources = Providers(Path(directory) / "queue.sqlite", version="local-v1", model=None)
    trial = build(sources, qualification=((50, 51), (60, 61)))
    assert trial.plan["budget"]["model_calls"] == 0
    decision = trial.run()
    assert decision.config is None
    assert decision.fallback == {"setting": 1}
```

Register only trusted Python callbacks. They run with the host's process
permissions. The example checks the worker protocol locally and provides
no network authentication or process isolation. Change `version` when
changing callback behavior, including a worker implementation, so that a
previous worker receipt cannot stand in for the new computation. Keep
qualification data out of prompts, job inputs and provider callbacks.
