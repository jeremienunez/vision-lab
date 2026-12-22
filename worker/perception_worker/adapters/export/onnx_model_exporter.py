"""ONNX export strategy covering FP32, FP16, and calibrated INT8 artifacts."""

import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Literal, NamedTuple

import numpy as np
from numpy.typing import NDArray

from perception_worker.adapters.export.onnx_compression import (
    convert_to_fp16,
    image_tensor,
    quantize_to_int8,
)
from perception_worker.adapters.export.onnx_graph_exporter import export_fp32_graph
from perception_worker.adapters.export.onnx_latency_benchmark import (
    measure_latency,
    open_session,
)
from perception_worker.adapters.export.yolo_accuracy_evaluator import evaluate_map50
from perception_worker.adapters.storage.local_calibration_store import (
    LocalCalibrationStore,
    validate_calibration_dataset,
)
from perception_worker.contracts.mobile_benchmark import ExportPrecision, MobileBenchmarkSummary
from perception_worker.contracts.model_export import ModelExportPayload
from perception_worker.domain.calibration import CalibrationValidation
from perception_worker.domain.model_export import ModelExportError, ModelExportResult
from perception_worker.domain.yolo_dataset import YoloDatasetSnapshot
from perception_worker.ports.dataset_snapshot_source import DatasetSnapshotSource

BYTES_PER_MEGABYTE = 1_000_000


class Compression(NamedTuple):
    method: Literal["none", "fp16_conversion", "ptq_static"]
    quantization_mode: Literal["none", "float16", "qdq_int8_per_channel"]


COMPRESSION: dict[ExportPrecision, Compression] = {
    "fp32": Compression(method="none", quantization_mode="none"),
    "fp16": Compression(method="fp16_conversion", quantization_mode="float16"),
    "int8": Compression(method="ptq_static", quantization_mode="qdq_int8_per_channel"),
}


class OnnxModelExporter:
    def __init__(
        self,
        *,
        artifact_root: Path,
        calibration_store: LocalCalibrationStore,
        snapshot_source: DatasetSnapshotSource,
        benchmark_iterations: int = 20,
        accuracy_evaluator: Callable[..., float | None] = evaluate_map50,
    ) -> None:
        self._artifact_root = artifact_root
        self._calibration_store = calibration_store
        self._snapshot_source = snapshot_source
        self._benchmark_iterations = benchmark_iterations
        self._accuracy_evaluator = accuracy_evaluator

    def export(self, job: ModelExportPayload) -> ModelExportResult:
        if job.format != "onnx":
            raise ModelExportError(
                f"{job.format} export is not implemented by the worker yet; request onnx instead"
            )

        source_path = local_artifact_path(job.artifact_uri)
        output_path = (
            self._artifact_root / "exports" / job.model_id / job.export_id
        ).resolve() / f"model-{job.precision}.onnx"
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with tempfile.TemporaryDirectory(prefix="perceptionlab-export-") as working_directory:
            working_root = Path(working_directory)
            graph_path = working_root / "model.onnx"
            takes_images = export_fp32_graph(artifact_path=source_path, output_path=graph_path)
            graph_input = open_session(graph_path).get_inputs()[0]
            input_shape = tuple(int(size) for size in graph_input.shape)
            calibration = self._compress(
                job=job,
                graph_path=graph_path,
                output_path=output_path,
                input_name=graph_input.name,
                input_shape=input_shape,
                takes_images=takes_images,
            )
            snapshot = self._snapshot_source.read(job.dataset_version_id) if takes_images else None
            latency = measure_latency(
                artifact_path=output_path,
                inputs=benchmark_inputs(input_shape=input_shape, snapshot=snapshot),
                iterations=self._benchmark_iterations,
            )
            map50 = (
                self._accuracy_evaluator(
                    artifact_path=output_path,
                    snapshot=snapshot,
                    image_size=input_shape[-1],
                    working_root=working_root / "accuracy",
                )
                if snapshot is not None
                else None
            )

        compression = COMPRESSION[job.precision]
        return ModelExportResult(
            artifact_uri=output_path.as_uri(),
            benchmark=MobileBenchmarkSummary(
                export_format=job.format,
                precision=job.precision,
                compression_method=compression.method,
                quantization_mode=compression.quantization_mode,
                export_runtime=latency.runtime,
                benchmark_device=latency.device,
                input_shape="x".join(str(size) for size in input_shape),
                iterations=self._benchmark_iterations,
                artifact_size_mb=round(output_path.stat().st_size / BYTES_PER_MEGABYTE, 6),
                load_time_ms=latency.load_time_ms,
                cold_latency_ms=latency.cold_latency_ms,
                warm_latency_p50_ms=latency.warm_latency_p50_ms,
                warm_latency_p95_ms=latency.warm_latency_p95_ms,
                calibration_dataset_version_id=(
                    calibration.dataset_version_id if calibration is not None else None
                ),
                calibration_frame_count=(
                    len(calibration.frame_paths) if calibration is not None else 0
                ),
                mAP50=map50,
            ),
        )

    def _compress(
        self,
        *,
        job: ModelExportPayload,
        graph_path: Path,
        output_path: Path,
        input_name: str,
        input_shape: tuple[int, ...],
        takes_images: bool,
    ) -> CalibrationValidation | None:
        if job.precision == "fp32":
            graph_path.replace(output_path)
            return None
        if job.precision == "fp16":
            convert_to_fp16(source_path=graph_path, output_path=output_path)
            return None
        if not takes_images:
            raise ModelExportError(
                "tiny_torch models take synthetic features, not images: "
                "int8 calibration needs a YOLO model"
            )

        calibration = validate_calibration_dataset(
            self._calibration_store.dataset_root(job.dataset_version_id)
        )
        if not calibration.valid:
            raise ModelExportError(
                "int8 export needs a valid calibration dataset "
                f"(run calibration-build first): {'; '.join(calibration.errors)}"
            )
        quantize_to_int8(
            source_path=graph_path,
            output_path=output_path,
            frame_paths=calibration.frame_paths,
            input_name=input_name,
            input_size=(input_shape[-2], input_shape[-1]),
        )
        return calibration


def local_artifact_path(artifact_uri: str) -> Path:
    if "://" in artifact_uri and not artifact_uri.startswith("file://"):
        raise ModelExportError(f"model artifact is not a local file: {artifact_uri}")

    artifact_path = Path(artifact_uri.removeprefix("file://"))
    if not artifact_path.is_file():
        raise ModelExportError(f"model artifact not found: {artifact_uri}")

    return artifact_path


def benchmark_inputs(
    *,
    input_shape: tuple[int, ...],
    snapshot: YoloDatasetSnapshot | None,
    limit: int = 8,
) -> tuple[NDArray[np.float32], ...]:
    """Real dataset images for detectors, a zero vector for feature models."""
    if snapshot is None or not snapshot.samples:
        return (np.zeros(input_shape, dtype=np.float32),)

    return tuple(
        image_tensor(sample.source_path, input_size=(input_shape[-2], input_shape[-1]))
        for sample in snapshot.samples[:limit]
    )
