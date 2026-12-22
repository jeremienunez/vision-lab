"""Real exports of tiny models: no weights download, no mocked runtime."""

import importlib
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from PIL import Image, ImageDraw

from perception_worker.adapters.export.onnx_latency_benchmark import open_session
from perception_worker.adapters.export.onnx_model_exporter import OnnxModelExporter
from perception_worker.adapters.storage.local_calibration_store import LocalCalibrationStore
from perception_worker.adapters.training.tiny_torch_trainer import TinyTorchTrainer
from perception_worker.contracts.mobile_benchmark import ExportFormat, ExportPrecision
from perception_worker.contracts.model_export import ModelExportPayload
from perception_worker.contracts.training_job import (
    TrainingHyperparametersPayload,
    TrainingJobPayload,
)
from perception_worker.domain.model_export import ModelExportError
from perception_worker.domain.yolo_dataset import (
    YoloDatasetAnnotation,
    YoloDatasetSample,
    YoloDatasetSnapshot,
)

VERSION_ID = "0193f0aa-0000-7000-8000-000000000002"
IMAGE_SIZE = 64


class StaticSnapshotSource:
    def __init__(self, snapshot: YoloDatasetSnapshot) -> None:
        self._snapshot = snapshot

    def read(self, dataset_version_id: str) -> YoloDatasetSnapshot:
        return self._snapshot


@pytest.fixture(scope="module")
def snapshot(tmp_path_factory: pytest.TempPathFactory) -> YoloDatasetSnapshot:
    root = tmp_path_factory.mktemp("frames")
    samples = []
    for index in range(6):
        image = Image.new("RGB", (96, 64), color=(30, 30 + index * 10, 60))
        ImageDraw.Draw(image).rectangle((20 + index, 16, 60 + index, 48), fill=(220, 40, 40))
        source_path = root / f"frame-{index}.png"
        image.save(source_path)
        samples.append(
            YoloDatasetSample(
                sample_id=f"sample-{index}",
                source_path=source_path,
                filename=source_path.name,
                split_name="validation" if index == 5 else "train",
                annotations=(
                    YoloDatasetAnnotation(
                        class_id=0,
                        class_name="cup",
                        bbox_x=(20 + index) / 96,
                        bbox_y=0.25,
                        bbox_width=40 / 96,
                        bbox_height=0.5,
                    ),
                ),
            )
        )
    return YoloDatasetSnapshot(
        dataset_version_id=VERSION_ID,
        classes=("cup",),
        samples=tuple(samples),
    )


@pytest.fixture(scope="module")
def yolo_artifact(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """An untrained nano detector built from the architecture file shipped with Ultralytics."""
    artifact_path = tmp_path_factory.mktemp("yolo") / "best.pt"
    model = importlib.import_module("ultralytics").YOLO("yolo11n.yaml")
    model.ckpt = {"train_args": {"imgsz": IMAGE_SIZE}}
    model.save(str(artifact_path))
    return artifact_path


def make_job(
    artifact_path: Path,
    precision: ExportPrecision,
    export_format: ExportFormat = "onnx",
) -> ModelExportPayload:
    return ModelExportPayload(
        export_id=f"export-{precision}",
        model_id="model_001",
        dataset_version_id=VERSION_ID,
        artifact_uri=artifact_path.as_uri(),
        format=export_format,
        precision=precision,
    )


def make_exporter(root: Path, snapshot: YoloDatasetSnapshot) -> OnnxModelExporter:
    return OnnxModelExporter(
        artifact_root=root / "artifacts",
        calibration_store=LocalCalibrationStore(root=root / "calibration"),
        snapshot_source=StaticSnapshotSource(snapshot),
        benchmark_iterations=3,
    )


def initializer_types(artifact_path: Path) -> set[int]:
    onnx = importlib.import_module("onnx")
    return {tensor.data_type for tensor in onnx.load(artifact_path).graph.initializer}


def run_model(artifact_path: Path) -> Any:
    session = open_session(artifact_path)
    inputs = np.full((1, 3, IMAGE_SIZE, IMAGE_SIZE), 0.5, dtype=np.float32)
    return session.run(None, {session.get_inputs()[0].name: inputs})[0]


def test_yolo_exports_shrink_and_keep_the_detector_interface(
    tmp_path: Path,
    snapshot: YoloDatasetSnapshot,
    yolo_artifact: Path,
) -> None:
    exporter = make_exporter(tmp_path, snapshot)
    LocalCalibrationStore(root=tmp_path / "calibration").write(
        dataset_version_id=VERSION_ID,
        classes=snapshot.classes,
        samples=snapshot.samples[:5],
    )
    precisions: tuple[ExportPrecision, ...] = ("fp32", "fp16", "int8")

    results = {
        precision: exporter.export(make_job(yolo_artifact, precision)) for precision in precisions
    }

    paths = {
        precision: Path(result.artifact_uri.removeprefix("file://"))
        for precision, result in results.items()
    }
    sizes = {precision: path.stat().st_size for precision, path in paths.items()}
    assert sizes["fp16"] < sizes["fp32"] * 0.6
    assert sizes["int8"] < sizes["fp32"] * 0.5
    tensor_types = importlib.import_module("onnx").TensorProto
    assert tensor_types.FLOAT16 in initializer_types(paths["fp16"])
    assert tensor_types.INT8 in initializer_types(paths["int8"])

    reference = run_model(paths["fp32"])
    assert reference.dtype == np.float32
    for precision in ("fp16", "int8"):
        output = run_model(paths[precision])
        assert output.shape == reference.shape
        assert output.dtype == np.float32
    np.testing.assert_allclose(run_model(paths["fp16"]), reference, atol=0.5)

    int8_benchmark = results["int8"].benchmark
    assert int8_benchmark.compression_method == "ptq_static"
    assert int8_benchmark.calibration_dataset_version_id == VERSION_ID
    assert int8_benchmark.calibration_frame_count == 5
    assert int8_benchmark.input_shape == "1x3x64x64"
    assert int8_benchmark.mAP50 is not None
    assert results["fp16"].benchmark.compression_method == "fp16_conversion"
    assert yolo_artifact.parent.joinpath("best.onnx").exists() is False


def test_int8_export_requires_a_calibration_dataset(
    tmp_path: Path,
    snapshot: YoloDatasetSnapshot,
    yolo_artifact: Path,
) -> None:
    with pytest.raises(ModelExportError, match="run calibration-build first"):
        make_exporter(tmp_path, snapshot).export(make_job(yolo_artifact, "int8"))


def test_tiny_torch_artifact_exports_to_fp32_and_fp16(
    tmp_path: Path,
    snapshot: YoloDatasetSnapshot,
) -> None:
    training = TinyTorchTrainer(artifact_root=tmp_path / "models").train(
        TrainingJobPayload(
            job_id="job_001",
            dataset_version_id=VERSION_ID,
            model_family="tiny_torch",
            hyperparameters=TrainingHyperparametersPayload(
                epochs=1, batch_size=1, image_size=64, learning_rate=0.01
            ),
            classes=("cup", "book"),
        )
    )
    artifact_path = Path(training.artifact_uri.removeprefix("file://"))
    exporter = make_exporter(tmp_path, snapshot)

    for precision in ("fp32", "fp16"):
        result = exporter.export(make_job(artifact_path, precision))
        session = open_session(Path(result.artifact_uri.removeprefix("file://")))
        logits = session.run(None, {"features": np.ones((1, 4), dtype=np.float32)})[0]
        assert logits.shape == (1, 2)
        assert result.benchmark.input_shape == "1x4"
        assert result.benchmark.mAP50 is None

    with pytest.raises(ModelExportError, match="int8 calibration needs a YOLO model"):
        exporter.export(make_job(artifact_path, "int8"))


@pytest.mark.parametrize(
    ("artifact_uri", "message"),
    [
        ("file:///does/not/exist.pt", "model artifact not found"),
        ("artifact://models/job_001", "not a local file"),
    ],
)
def test_export_explains_unusable_artifacts(
    tmp_path: Path,
    snapshot: YoloDatasetSnapshot,
    artifact_uri: str,
    message: str,
) -> None:
    job = make_job(tmp_path, "fp32").model_copy(update={"artifact_uri": artifact_uri})

    with pytest.raises(ModelExportError, match=message):
        make_exporter(tmp_path, snapshot).export(job)


def test_export_rejects_files_that_are_not_checkpoints(
    tmp_path: Path,
    snapshot: YoloDatasetSnapshot,
) -> None:
    artifact_path = tmp_path / "model.pt"
    artifact_path.write_bytes(b"not a checkpoint")

    with pytest.raises(ModelExportError, match="not a readable checkpoint"):
        make_exporter(tmp_path, snapshot).export(make_job(artifact_path, "fp32"))


def test_coreml_export_fails_with_a_readable_message(
    tmp_path: Path,
    snapshot: YoloDatasetSnapshot,
    yolo_artifact: Path,
) -> None:
    with pytest.raises(ModelExportError, match="coreml export is not implemented"):
        make_exporter(tmp_path, snapshot).export(make_job(yolo_artifact, "fp16", "coreml"))
