"""Compare a single-process executor, pooled workers and optional Dask on one host."""

from __future__ import annotations

import argparse
import json
from importlib import import_module
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from typing import Any

from librsi.distributed import Experiment, ExperimentQueue, Worker, run_workers
from librsi.identity import digest
from librsi.resources import Budget, Ledger


def _measure(job: Experiment, ledger: Ledger) -> dict[str, int]:
    """A reproducible CPU-bound residual calculation with exact integer outputs."""
    x = job.inputs["parameter"]
    count = job.inputs["count"]
    ledger.charge(compute_units=count)
    return {"loss": sum((x * i % 103 - 37) ** 2 for i in range(count))}


def _drain(path: Path, worker: str, slots: int) -> int:
    return run_workers(
        ExperimentQueue(path), [Worker(worker, "integer-v1", ("loss",), slots)], {"loss": _measure}
    )


def compare(*, jobs: int = 48, count: int = 100_000, dask: bool = False) -> dict[str, Any]:
    """Include queue costs in all arms and cluster startup separately."""
    if min(jobs, count) < 1:
        raise ValueError("supply positive work counts")
    summary: dict[str, Any] = {"jobs": jobs, "units_per_job": count, "arms": {}}
    with TemporaryDirectory() as directory:
        for arm in ("serial", "threads", *(("dask",) if dask else ())):
            path = Path(directory) / f"{arm}.db"
            queue = ExperimentQueue(path)
            queue.start("measure", Budget(jobs))
            roots = [
                queue.submit(
                    Experiment(
                        "measure", str(i), "loss", "integer-v1", {"parameter": i, "count": count}
                    )
                )
                for i in range(jobs)
            ]
            started = perf_counter()
            if arm == "dask":
                cluster_api = import_module("distributed")

                summary["distributed_version"] = version("distributed")
                with (
                    cluster_api.LocalCluster(
                        n_workers=2,
                        threads_per_worker=1,
                        processes=True,
                        dashboard_address=None,
                        host="127.0.0.1",
                    ) as cluster,
                    cluster_api.Client(cluster) as client,
                ):
                    summary["cluster_startup_seconds"] = perf_counter() - started
                    started = perf_counter()
                    done = sum(
                        client.gather(
                            [client.submit(_drain, path, str(i), 1, pure=False) for i in range(2)]
                        )
                    )
                    duration = perf_counter() - started
            else:
                done = _drain(path, "cpu", 1 if arm == "serial" else 2)
                duration = perf_counter() - started
            outputs = [queue.inspect(key)["attempts"][0]["outcome"]["output"] for key in roots]
            if done != jobs or any(row is None for row in outputs):
                raise RuntimeError("expected exactly one successful execution per job")
            summary["arms"][arm] = dict(
                seconds=duration,
                outputs=digest(outputs),
                units=queue.usage("measure")["charged"]["compute_units"],
            )
    if len({result["outputs"] for result in summary["arms"].values()}) != 1:
        raise RuntimeError("execution providers disagree")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dask", action="store_true")
    print(json.dumps(compare(dask=parser.parse_args().dask), indent=2))
