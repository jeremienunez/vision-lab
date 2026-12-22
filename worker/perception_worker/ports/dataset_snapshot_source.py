"""Dataset version snapshot port."""

from typing import Protocol

from perception_worker.domain.yolo_dataset import YoloDatasetSnapshot


class DatasetSnapshotSource(Protocol):
    def read(self, dataset_version_id: str) -> YoloDatasetSnapshot:
        """Read the samples and annotations frozen in one dataset version."""
        ...
