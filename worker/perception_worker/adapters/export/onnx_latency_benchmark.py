"""Measure ONNX artifacts with ONNX Runtime on the worker host."""

import importlib
import platform
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray


@dataclass(frozen=True)
class LatencyMeasurement:
    runtime: str
    device: str
    load_time_ms: float
    cold_latency_ms: float
    warm_latency_p50_ms: float
    warm_latency_p95_ms: float


def measure_latency(
    *,
    artifact_path: Path,
    inputs: tuple[NDArray[np.float32], ...],
    iterations: int,
) -> LatencyMeasurement:
    started_at = time.perf_counter()
    session = open_session(artifact_path)
    load_time_ms = elapsed_ms(started_at)
    input_name = session.get_inputs()[0].name

    def run(index: int) -> float:
        run_started_at = time.perf_counter()
        session.run(None, {input_name: inputs[index % len(inputs)]})
        return elapsed_ms(run_started_at)

    cold_latency_ms = run(0)
    warm_latencies = [run(index) for index in range(iterations)]

    return LatencyMeasurement(
        runtime=f"onnxruntime-{importlib.import_module('onnxruntime').__version__}-cpu",
        device=f"worker-host-{platform.system().lower()}-{platform.machine()}",
        load_time_ms=round(load_time_ms, 3),
        cold_latency_ms=round(cold_latency_ms, 3),
        warm_latency_p50_ms=round(float(np.percentile(warm_latencies, 50)), 3),
        warm_latency_p95_ms=round(float(np.percentile(warm_latencies, 95)), 3),
    )


def open_session(artifact_path: Path) -> Any:
    onnxruntime = importlib.import_module("onnxruntime")
    return onnxruntime.InferenceSession(str(artifact_path), providers=["CPUExecutionProvider"])


def elapsed_ms(started_at: float) -> float:
    return (time.perf_counter() - started_at) * 1000
