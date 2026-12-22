import json
from pathlib import Path

from perception_worker.contracts.mobile_benchmark import MobileBenchmarkSummary

SCHEMA_PATH = (
    Path(__file__).parents[2] / "contracts" / "mobile_benchmark_summary.schema.json"
)


def make_summary(map50: float | None = 0.5) -> MobileBenchmarkSummary:
    return MobileBenchmarkSummary(
        export_format="onnx",
        precision="int8",
        compression_method="ptq_static",
        quantization_mode="qdq_int8_per_channel",
        export_runtime="onnxruntime-1.32.0-cpu",
        benchmark_device="worker-host-linux-x86_64",
        input_shape="1x3x640x640",
        iterations=20,
        artifact_size_mb=3.1,
        load_time_ms=40.0,
        cold_latency_ms=22.0,
        warm_latency_p50_ms=18.0,
        warm_latency_p95_ms=20.0,
        calibration_dataset_version_id="dsv_001",
        calibration_frame_count=120,
        mAP50=map50,
    )


def test_summary_matches_the_published_schema() -> None:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    complete = make_summary().model_dump(exclude_none=True)
    minimal = make_summary(map50=None).model_dump(
        exclude_none=True, exclude={"calibration_dataset_version_id"}
    )

    assert set(complete) == set(schema["properties"])
    assert set(minimal) == set(schema["required"])


def test_registry_entries_are_flat_and_grouped_by_variant() -> None:
    entries = make_summary(map50=None).registry_entries(artifact_uri="file:///model-int8.onnx")

    assert entries["onnx_int8.compression_method"] == "ptq_static"
    assert entries["onnx_int8.calibration_dataset_version_id"] == "dsv_001"
    assert entries["onnx_int8.artifact_uri"] == "file:///model-int8.onnx"
    assert "onnx_int8.mAP50" not in entries
    assert all(key.startswith("onnx_int8.") for key in entries)
