"""Application service that builds a calibration dataset from a dataset version."""

from pathlib import Path
from typing import Protocol

from perception_worker.domain.calibration import evenly_spaced_indexes
from perception_worker.domain.yolo_dataset import YoloDatasetSample
from perception_worker.ports.dataset_snapshot_source import DatasetSnapshotSource


class CalibrationStore(Protocol):
    def write(
        self,
        *,
        dataset_version_id: str,
        classes: tuple[str, ...],
        samples: tuple[YoloDatasetSample, ...],
    ) -> Path:
        ...


class CalibrationDatasetBuilder:
    def __init__(self, *, source: DatasetSnapshotSource, store: CalibrationStore) -> None:
        self._source = source
        self._store = store

    def build(self, *, dataset_version_id: str, max_frames: int) -> Path:
        snapshot = self._source.read(dataset_version_id)
        candidates = tuple(
            sample for sample in snapshot.samples if sample.split_name in {"train", "validation"}
        )
        if not candidates:
            raise ValueError("dataset version has no train or validation sample to calibrate with")

        selected = tuple(
            candidates[index]
            for index in evenly_spaced_indexes(total=len(candidates), limit=max_frames)
        )

        return self._store.write(
            dataset_version_id=dataset_version_id,
            classes=snapshot.classes,
            samples=selected,
        )
