"""Local filesystem layout for calibration datasets.

Convention, one directory per dataset version:

    <calibration root>/<dataset_version_id>/calibration.json
    <calibration root>/<dataset_version_id>/images/<sample_id><extension>
"""

import hashlib
import shutil
from pathlib import Path

from PIL import Image, UnidentifiedImageError
from pydantic import ValidationError

from perception_worker.contracts.calibration import CalibrationFrame, CalibrationManifest
from perception_worker.domain.calibration import (
    RECOMMENDED_MINIMUM_FRAMES,
    CalibrationValidation,
)
from perception_worker.domain.yolo_dataset import YoloDatasetSample

MANIFEST_FILENAME = "calibration.json"


class LocalCalibrationStore:
    def __init__(self, root: Path) -> None:
        self._root = root

    def dataset_root(self, dataset_version_id: str) -> Path:
        return self._root / dataset_version_id

    def write(
        self,
        *,
        dataset_version_id: str,
        classes: tuple[str, ...],
        samples: tuple[YoloDatasetSample, ...],
    ) -> Path:
        dataset_root = self.dataset_root(dataset_version_id)
        image_root = dataset_root / "images"
        if image_root.exists():
            shutil.rmtree(image_root)
        image_root.mkdir(parents=True)

        frames = []
        for sample in samples:
            filename = f"{sample.sample_id}{Path(sample.filename).suffix.lower()}"
            shutil.copyfile(sample.source_path, image_root / filename)
            frames.append(
                CalibrationFrame.model_validate(
                    {
                        "path": f"images/{filename}",
                        "sample_id": sample.sample_id,
                        "split": sample.split_name,
                        "sha256": file_sha256(image_root / filename),
                        "classes": tuple(
                            sorted({annotation.class_name for annotation in sample.annotations})
                        ),
                    }
                )
            )

        manifest = CalibrationManifest(
            dataset_version_id=dataset_version_id,
            classes=classes,
            frames=tuple(frames),
        )
        (dataset_root / MANIFEST_FILENAME).write_text(
            manifest.model_dump_json(indent=2) + "\n",
            encoding="utf-8",
        )

        return dataset_root


def validate_calibration_dataset(dataset_root: Path, *, min_frames: int = 1) -> CalibrationValidation:
    """Check a calibration directory before quantization relies on it."""
    manifest_path = dataset_root / MANIFEST_FILENAME
    if not manifest_path.is_file():
        return invalid_calibration(dataset_root, f"{MANIFEST_FILENAME} not found in {dataset_root}")

    try:
        manifest = CalibrationManifest.model_validate_json(manifest_path.read_bytes())
    except ValidationError as error:
        first_error = error.errors()[0]
        location = ".".join(str(part) for part in first_error["loc"]) or "manifest"
        return invalid_calibration(
            dataset_root, f"{MANIFEST_FILENAME} is invalid: {location}: {first_error['msg']}"
        )

    errors: list[str] = []
    warnings: list[str] = []
    frame_paths: list[Path] = []
    if manifest.dataset_version_id != dataset_root.resolve().name:
        errors.append(
            f"directory name must be the dataset version id {manifest.dataset_version_id}"
        )

    for frame in manifest.frames:
        frame_error = calibration_frame_error(dataset_root=dataset_root, frame=frame)
        if frame_error is None:
            frame_paths.append(dataset_root / frame.path)
        else:
            errors.append(f"{frame.path}: {frame_error}")

    if len(manifest.frames) < min_frames:
        errors.append(f"{len(manifest.frames)} frame(s), at least {min_frames} required")
    elif len(manifest.frames) < RECOMMENDED_MINIMUM_FRAMES:
        warnings.append(
            f"{len(manifest.frames)} frame(s), {RECOMMENDED_MINIMUM_FRAMES} to 500 recommended"
        )

    if len({frame.sha256 for frame in manifest.frames}) < len(manifest.frames):
        warnings.append("some frames are identical")

    covered_classes = {class_name for frame in manifest.frames for class_name in frame.classes}
    missing_classes = [name for name in manifest.classes if name not in covered_classes]
    if missing_classes:
        warnings.append(f"no frame annotated with: {', '.join(missing_classes)}")

    return CalibrationValidation(
        root=dataset_root,
        dataset_version_id=manifest.dataset_version_id,
        frame_paths=tuple(frame_paths),
        errors=tuple(errors),
        warnings=tuple(warnings),
    )


def calibration_frame_error(*, dataset_root: Path, frame: CalibrationFrame) -> str | None:
    if frame.split == "test":
        return "test samples must stay out of calibration"

    frame_path = (dataset_root / frame.path).resolve()
    if not frame_path.is_relative_to(dataset_root.resolve()):
        return "path escapes the calibration directory"
    if not frame_path.is_file():
        return "file not found"
    if file_sha256(frame_path) != frame.sha256:
        return "content does not match its sha256"

    try:
        with Image.open(frame_path) as image:
            image.load()
    except (UnidentifiedImageError, OSError):
        return "not a readable image"

    return None


def invalid_calibration(dataset_root: Path, error: str) -> CalibrationValidation:
    return CalibrationValidation(
        root=dataset_root,
        dataset_version_id=None,
        frame_paths=(),
        errors=(error,),
        warnings=(),
    )


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
