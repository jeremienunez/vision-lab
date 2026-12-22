import json
from pathlib import Path

import pytest
from PIL import Image
from typer.testing import CliRunner

from perception_worker.adapters.storage.local_calibration_store import (
    LocalCalibrationStore,
    validate_calibration_dataset,
)
from perception_worker.app.build_calibration_dataset import CalibrationDatasetBuilder
from perception_worker.domain.yolo_dataset import (
    YoloDatasetAnnotation,
    YoloDatasetSample,
    YoloDatasetSnapshot,
)
from perception_worker.entrypoints.cli import app

VERSION_ID = "0193f0aa-0000-7000-8000-000000000001"


class StaticSnapshotSource:
    def __init__(self, samples: tuple[YoloDatasetSample, ...]) -> None:
        self._samples = samples

    def read(self, dataset_version_id: str) -> YoloDatasetSnapshot:
        return YoloDatasetSnapshot(
            dataset_version_id=dataset_version_id,
            classes=("cup", "book"),
            samples=self._samples,
        )


def make_sample(root: Path, index: int, split_name: str) -> YoloDatasetSample:
    source_path = root / f"source-{index}.png"
    Image.new("RGB", (8, 8), color=(index, 0, 0)).save(source_path)
    return YoloDatasetSample(
        sample_id=f"sample-{index}",
        source_path=source_path,
        filename="camera.PNG",
        split_name=split_name,
        annotations=(
            YoloDatasetAnnotation(
                class_id=0,
                class_name="cup",
                bbox_x=0.1,
                bbox_y=0.1,
                bbox_width=0.2,
                bbox_height=0.2,
            ),
        ),
    )


def build(tmp_path: Path, splits: tuple[str, ...], max_frames: int = 10) -> Path:
    samples = tuple(make_sample(tmp_path, index, split) for index, split in enumerate(splits))
    return CalibrationDatasetBuilder(
        source=StaticSnapshotSource(samples),
        store=LocalCalibrationStore(root=tmp_path / "calibration"),
    ).build(dataset_version_id=VERSION_ID, max_frames=max_frames)


def test_builder_keeps_test_samples_out_and_follows_the_convention(tmp_path: Path) -> None:
    dataset_root = build(tmp_path, ("train", "validation", "test"))

    assert dataset_root == tmp_path / "calibration" / VERSION_ID
    assert sorted(path.name for path in (dataset_root / "images").iterdir()) == [
        "sample-0.png",
        "sample-1.png",
    ]
    validation = validate_calibration_dataset(dataset_root)
    assert validation.valid
    assert len(validation.frame_paths) == 2
    assert validation.warnings == (
        "2 frame(s), 100 to 500 recommended",
        "no frame annotated with: book",
    )


def test_builder_spreads_the_selection_and_replaces_previous_frames(tmp_path: Path) -> None:
    build(tmp_path, ("train",) * 9)
    dataset_root = build(tmp_path, ("train",) * 9, max_frames=3)

    assert sorted(path.stem for path in (dataset_root / "images").iterdir()) == [
        "sample-0",
        "sample-3",
        "sample-6",
    ]


def test_builder_rejects_versions_with_test_samples_only(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no train or validation sample"):
        build(tmp_path, ("test",))


def test_validation_reports_a_missing_manifest(tmp_path: Path) -> None:
    validation = validate_calibration_dataset(tmp_path)

    assert not validation.valid
    assert "calibration.json not found" in validation.errors[0]


def test_validation_rejects_tampered_missing_and_test_frames(tmp_path: Path) -> None:
    dataset_root = build(tmp_path, ("train", "train", "validation"))
    (dataset_root / "images" / "sample-0.png").write_bytes(b"tampered")
    (dataset_root / "images" / "sample-1.png").unlink()
    manifest = json.loads((dataset_root / "calibration.json").read_text(encoding="utf-8"))
    manifest["frames"][2]["split"] = "test"
    manifest["frames"].append({**manifest["frames"][0], "path": "../source-0.png"})
    (dataset_root / "calibration.json").write_text(json.dumps(manifest), encoding="utf-8")

    assert validate_calibration_dataset(dataset_root).errors == (
        "images/sample-0.png: content does not match its sha256",
        "images/sample-1.png: file not found",
        "images/sample-2.png: test samples must stay out of calibration",
        "../source-0.png: path escapes the calibration directory",
    )


def test_validation_rejects_a_directory_named_after_another_version(tmp_path: Path) -> None:
    dataset_root = build(tmp_path, ("train",))
    renamed_root = dataset_root.rename(tmp_path / "calibration" / "other-version")

    assert validate_calibration_dataset(renamed_root).errors == (
        f"directory name must be the dataset version id {VERSION_ID}",
    )


def test_calibration_validate_command_exits_with_an_error_when_invalid(tmp_path: Path) -> None:
    dataset_root = build(tmp_path, ("train",))
    runner = CliRunner()

    accepted = runner.invoke(app, ["calibration-validate", str(dataset_root)])
    rejected = runner.invoke(app, ["calibration-validate", str(dataset_root), "--min-frames", "2"])

    assert accepted.exit_code == 0
    assert json.loads(accepted.stdout)["frame_count"] == 1
    assert rejected.exit_code == 1
    assert json.loads(rejected.stdout)["errors"] == ["1 frame(s), at least 2 required"]
