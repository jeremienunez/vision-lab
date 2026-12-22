"""Materialize immutable dataset versions into Ultralytics YOLO layout."""

import json
import shutil
from pathlib import Path

from perception_worker.contracts.training_job import TrainingJobPayload
from perception_worker.domain.yolo_dataset import (
    MaterializedYoloDataset,
    YoloDatasetAnnotation,
    YoloDatasetSnapshot,
)
from perception_worker.ports.dataset_snapshot_source import DatasetSnapshotSource

YOLO_SPLITS = ("train", "validation", "test")


class LocalYoloDatasetWriter:
    def __init__(self, root: Path) -> None:
        self._root = root

    def write(self, *, job_id: str, snapshot: YoloDatasetSnapshot) -> MaterializedYoloDataset:
        dataset_root = self._root / job_id / "dataset"
        if dataset_root.exists():
            shutil.rmtree(dataset_root)

        for split_name in YOLO_SPLITS:
            (dataset_root / "images" / split_name).mkdir(parents=True, exist_ok=True)
            (dataset_root / "labels" / split_name).mkdir(parents=True, exist_ok=True)

        annotation_count = 0
        split_sample_counts = {split_name: 0 for split_name in YOLO_SPLITS}
        used_stems: dict[str, set[str]] = {split_name: set() for split_name in YOLO_SPLITS}
        for sample in snapshot.samples:
            split_name = normalized_split_name(sample.split_name)
            split_sample_counts[split_name] += 1
            filename = safe_filename(sample.filename)
            if Path(filename).stem in used_stems[split_name]:
                filename = f"{sample.sample_id}-{filename}"
            used_stems[split_name].add(Path(filename).stem)
            image_path = dataset_root / "images" / split_name / filename
            label_path = dataset_root / "labels" / split_name / f"{Path(filename).stem}.txt"
            shutil.copyfile(sample.source_path, image_path)
            label_path.write_text(
                "".join(yolo_line(annotation) for annotation in sample.annotations),
                encoding="utf-8",
            )
            annotation_count += len(sample.annotations)

        data_yaml_path = dataset_root / "data.yaml"
        data_yaml_path.write_text(
            data_yaml_content(
                dataset_root=dataset_root,
                classes=snapshot.classes,
                split_sample_counts=split_sample_counts,
            ),
            encoding="utf-8",
        )

        return MaterializedYoloDataset(
            root=dataset_root,
            data_yaml_path=data_yaml_path,
            sample_count=len(snapshot.samples),
            annotation_count=annotation_count,
        )


class SnapshotYoloDatasetMaterializer:
    def __init__(self, *, source: DatasetSnapshotSource, writer: LocalYoloDatasetWriter) -> None:
        self._source = source
        self._writer = writer

    def materialize(self, job: TrainingJobPayload) -> MaterializedYoloDataset:
        snapshot = self._source.read(job.dataset_version_id)

        return self._writer.write(job_id=job.job_id, snapshot=snapshot)


def normalized_split_name(split_name: str) -> str:
    normalized = split_name.strip().lower()
    if normalized == "val":
        return "validation"
    if normalized not in YOLO_SPLITS:
        raise ValueError(f"unsupported YOLO split: {split_name}")
    return normalized


def safe_filename(filename: str) -> str:
    name = Path(filename).name
    if not name:
        raise ValueError("YOLO sample filename is required")
    return name


def yolo_line(annotation: YoloDatasetAnnotation) -> str:
    center_x = annotation.bbox_x + annotation.bbox_width / 2
    center_y = annotation.bbox_y + annotation.bbox_height / 2

    return (
        f"{annotation.class_id} "
        f"{center_x:.6f} "
        f"{center_y:.6f} "
        f"{annotation.bbox_width:.6f} "
        f"{annotation.bbox_height:.6f}\n"
    )


def data_yaml_content(
    *,
    dataset_root: Path,
    classes: tuple[str, ...],
    split_sample_counts: dict[str, int],
) -> str:
    names = "".join(
        f"  {index}: {json.dumps(class_name)}\n"
        for index, class_name in enumerate(classes)
    )
    validation_path = (
        "images/validation"
        if split_sample_counts.get("validation", 0) > 0
        else "images/train"
    )

    return (
        f"path: {dataset_root}\n"
        "train: images/train\n"
        f"val: {validation_path}\n"
        "test: images/test\n"
        "names:\n"
        f"{names}"
    )
