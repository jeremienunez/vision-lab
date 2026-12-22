"""Read immutable dataset version snapshots from PostgreSQL."""

import uuid
from collections import defaultdict
from pathlib import Path
from typing import Any

import psycopg

from perception_worker.domain.yolo_dataset import (
    YoloDatasetAnnotation,
    YoloDatasetSample,
    YoloDatasetSnapshot,
)


class PostgresDatasetSnapshotSource:
    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    def read(self, dataset_version_id: str) -> YoloDatasetSnapshot:
        version_id = uuid.UUID(dataset_version_id)
        with psycopg.connect(self._database_url) as connection:
            version_row = connection.execute(
                """
                SELECT dataset_id, classes_snapshot, split_config
                FROM dataset_versions
                WHERE id = %s
                """,
                (version_id,),
            ).fetchone()
            if version_row is None:
                raise ValueError(f"dataset version does not exist: {dataset_version_id}")

            samples = load_frozen_samples(connection=connection, version_id=version_id)
            if not samples:
                samples = load_unfrozen_samples(
                    connection=connection,
                    dataset_id=version_row[0],
                    split_config=dict(version_row[2]),
                )

        return YoloDatasetSnapshot(
            dataset_version_id=dataset_version_id,
            classes=tuple(str(class_name) for class_name in version_row[1]),
            samples=tuple(samples),
        )


def load_frozen_samples(
    *,
    connection: psycopg.Connection[Any],
    version_id: uuid.UUID,
) -> list[YoloDatasetSample]:
    sample_rows = connection.execute(
        """
        SELECT samples.id, samples.storage_uri, samples.filename, version_samples.split_name
        FROM dataset_version_samples version_samples
        JOIN samples ON samples.id = version_samples.sample_id
        WHERE version_samples.dataset_version_id = %s
        ORDER BY samples.created_at ASC, samples.id ASC
        """,
        (version_id,),
    ).fetchall()
    annotation_rows = connection.execute(
        """
        SELECT annotations.sample_id, annotations.class_id, annotations.class_name,
               annotations.bbox_x::real, annotations.bbox_y::real,
               annotations.bbox_width::real, annotations.bbox_height::real
        FROM dataset_version_annotations version_annotations
        JOIN annotations ON annotations.id = version_annotations.annotation_id
        WHERE version_annotations.dataset_version_id = %s
        ORDER BY annotations.created_at ASC, annotations.id ASC
        """,
        (version_id,),
    ).fetchall()

    return snapshot_samples(sample_rows=sample_rows, annotation_rows=annotation_rows)


def load_unfrozen_samples(
    *,
    connection: psycopg.Connection[Any],
    dataset_id: uuid.UUID,
    split_config: dict[str, str],
) -> list[YoloDatasetSample]:
    """Versions created before the API froze their members only know the current dataset."""
    rows = connection.execute(
        """
        SELECT id, storage_uri, filename
        FROM samples
        WHERE dataset_id = %s
        ORDER BY created_at ASC, id ASC
        """,
        (dataset_id,),
    ).fetchall()
    split_names = fallback_split_names(sample_count=len(rows), split_config=split_config)
    annotation_rows = connection.execute(
        """
        SELECT sample_id, class_id, class_name,
               bbox_x::real, bbox_y::real, bbox_width::real, bbox_height::real
        FROM annotations
        WHERE dataset_id = %s
        ORDER BY created_at ASC, id ASC
        """,
        (dataset_id,),
    ).fetchall()

    return snapshot_samples(
        sample_rows=[(*row, split_names[index]) for index, row in enumerate(rows)],
        annotation_rows=annotation_rows,
    )


def snapshot_samples(
    *,
    sample_rows: list[tuple[Any, ...]],
    annotation_rows: list[tuple[Any, ...]],
) -> list[YoloDatasetSample]:
    annotations: dict[uuid.UUID, list[YoloDatasetAnnotation]] = defaultdict(list)
    for row in annotation_rows:
        annotations[row[0]].append(
            YoloDatasetAnnotation(
                class_id=int(row[1]),
                class_name=str(row[2]),
                bbox_x=float(row[3]),
                bbox_y=float(row[4]),
                bbox_width=float(row[5]),
                bbox_height=float(row[6]),
            )
        )

    return [
        YoloDatasetSample(
            sample_id=str(row[0]),
            source_path=path_from_storage_uri(str(row[1])),
            filename=str(row[2]),
            split_name=str(row[3]),
            annotations=tuple(annotations[row[0]]),
        )
        for row in sample_rows
    ]


def fallback_split_names(*, sample_count: int, split_config: dict[str, str]) -> list[str]:
    if sample_count == 0:
        return []
    if not split_config:
        return ["train" for _index in range(sample_count)]

    train_count = split_count(
        sample_count=sample_count,
        percentage=split_config.get("train", "100"),
    )
    validation_count = split_count(
        sample_count=sample_count,
        percentage=split_config.get("validation", "0"),
    )
    split_names = (
        ["train"] * train_count
        + ["validation"] * validation_count
        + ["test"] * sample_count
    )

    return split_names[:sample_count]


def split_count(*, sample_count: int, percentage: str) -> int:
    return int(sample_count * max(0, min(100, int(percentage))) / 100)


def path_from_storage_uri(storage_uri: str) -> Path:
    return Path(storage_uri.removeprefix("file://"))
