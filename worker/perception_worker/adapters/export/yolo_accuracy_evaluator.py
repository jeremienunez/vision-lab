"""Evaluate exported YOLO artifacts on the validation split of their dataset version."""

import importlib
from pathlib import Path

from perception_worker.adapters.training.yolo_dataset_materializer import LocalYoloDatasetWriter
from perception_worker.domain.yolo_dataset import YoloDatasetSnapshot


def evaluate_map50(
    *,
    artifact_path: Path,
    snapshot: YoloDatasetSnapshot,
    image_size: int,
    working_root: Path,
) -> float | None:
    """Return mAP50, or None when the version holds no annotated validation sample."""
    if not any(
        sample.split_name == "validation" and sample.annotations for sample in snapshot.samples
    ):
        return None

    dataset = LocalYoloDatasetWriter(root=working_root).write(job_id="eval", snapshot=snapshot)
    model = importlib.import_module("ultralytics").YOLO(str(artifact_path), task="detect")
    metrics = model.val(
        data=str(dataset.data_yaml_path),
        imgsz=image_size,
        batch=1,
        device="cpu",
        workers=0,
        plots=False,
        verbose=False,
        project=str(working_root),
        name="val",
        exist_ok=True,
    )

    return round(float(metrics.box.map50), 6)
