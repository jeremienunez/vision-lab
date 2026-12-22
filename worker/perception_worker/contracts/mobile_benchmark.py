"""Strict contract for the benchmark summary attached to an exported model artifact."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ExportFormat = Literal["onnx", "coreml"]
ExportPrecision = Literal["fp32", "fp16", "int8"]


class MobileBenchmarkSummary(BaseModel):
    """Mirrors `contracts/mobile_benchmark_summary.schema.json`.

    Latencies are measured on `benchmark_device`, which is the worker host and not a phone.
    """

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    schema_version: Literal["1"] = "1"
    export_format: ExportFormat
    precision: ExportPrecision
    compression_method: Literal["none", "fp16_conversion", "ptq_static"]
    quantization_mode: Literal["none", "float16", "qdq_int8_per_channel"]
    export_runtime: str = Field(min_length=1)
    benchmark_device: str = Field(min_length=1)
    input_shape: str = Field(min_length=1)
    iterations: int = Field(gt=0)
    artifact_size_mb: float = Field(gt=0)
    load_time_ms: float = Field(ge=0)
    cold_latency_ms: float = Field(ge=0)
    warm_latency_p50_ms: float = Field(ge=0)
    warm_latency_p95_ms: float = Field(ge=0)
    calibration_dataset_version_id: str | None = None
    calibration_frame_count: int = Field(default=0, ge=0)
    mAP50: float | None = Field(default=None, ge=0, le=1)

    def registry_entries(self, *, artifact_uri: str) -> dict[str, object]:
        """Flat keys merged into the model registry summary, one group per exported variant."""
        prefix = f"{self.export_format}_{self.precision}"
        entries: dict[str, object] = {
            f"{prefix}.{field}": value
            for field, value in self.model_dump(exclude_none=True).items()
            if field not in {"schema_version", "export_format", "precision"}
        }
        entries[f"{prefix}.artifact_uri"] = artifact_uri

        return entries
