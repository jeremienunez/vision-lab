import uuid

import psycopg
import pytest
from postgres_schema import required_test_database_url
from psycopg.types.json import Jsonb

from perception_worker.adapters.db.postgres_dataset_snapshot_source import (
    PostgresDatasetSnapshotSource,
)


@pytest.fixture()
def database_url() -> str:
    return required_test_database_url()


def test_snapshot_ignores_samples_and_annotations_added_after_the_version(
    database_url: str,
) -> None:
    dataset_id, version_id = insert_dataset_version(database_url)
    frozen_id = insert_annotated_sample(database_url, dataset_id, "camera.png")
    with psycopg.connect(database_url) as connection:
        connection.execute(
            """
            INSERT INTO dataset_version_samples (
                dataset_version_id, dataset_id, sample_id, split_name
            )
            VALUES (%s, %s, %s, 'validation')
            """,
            (version_id, dataset_id, frozen_id),
        )
        connection.execute(
            """
            INSERT INTO dataset_version_annotations (dataset_version_id, dataset_id, annotation_id)
            SELECT %s, dataset_id, id FROM annotations WHERE sample_id = %s
            """,
            (version_id, frozen_id),
        )
    insert_annotation(database_url, dataset_id, frozen_id)
    insert_annotated_sample(database_url, dataset_id, "late.png")

    snapshot = PostgresDatasetSnapshotSource(database_url).read(str(version_id))

    assert snapshot.classes == ("cup",)
    assert [(sample.filename, sample.split_name) for sample in snapshot.samples] == [
        ("camera.png", "validation")
    ]
    assert len(snapshot.samples[0].annotations) == 1


def test_snapshot_reads_the_dataset_for_versions_without_frozen_members(
    database_url: str,
) -> None:
    dataset_id, version_id = insert_dataset_version(database_url)
    insert_annotated_sample(database_url, dataset_id, "camera.png")

    snapshot = PostgresDatasetSnapshotSource(database_url).read(str(version_id))

    assert [(sample.filename, sample.split_name) for sample in snapshot.samples] == [
        ("camera.png", "train")
    ]
    assert len(snapshot.samples[0].annotations) == 1


def test_snapshot_rejects_unknown_versions(database_url: str) -> None:
    with pytest.raises(ValueError, match="dataset version does not exist"):
        PostgresDatasetSnapshotSource(database_url).read(str(uuid.uuid4()))


def insert_dataset_version(database_url: str) -> tuple[uuid.UUID, uuid.UUID]:
    dataset_id, version_id = uuid.uuid4(), uuid.uuid4()
    with psycopg.connect(database_url) as connection:
        connection.execute(
            """
            INSERT INTO datasets (id, name, task_type, classes)
            VALUES (%s, %s, 'object_detection', %s)
            """,
            (dataset_id, f"snapshot-{dataset_id}", Jsonb(["cup"])),
        )
        connection.execute(
            "INSERT INTO dataset_classes (dataset_id, class_id, class_name) VALUES (%s, 0, 'cup')",
            (dataset_id,),
        )
        connection.execute(
            """
            INSERT INTO dataset_versions (
                id, dataset_id, version_name, sample_count, annotation_count, classes_snapshot
            )
            VALUES (%s, %s, 'v1', 1, 1, %s)
            """,
            (version_id, dataset_id, Jsonb(["cup"])),
        )
    return dataset_id, version_id


def insert_annotated_sample(
    database_url: str, dataset_id: uuid.UUID, filename: str
) -> uuid.UUID:
    sample_id = uuid.uuid4()
    with psycopg.connect(database_url) as connection:
        connection.execute(
            """
            INSERT INTO samples (
                id, dataset_id, storage_uri, filename, mime_type, width, height, size_bytes, checksum
            )
            VALUES (%s, %s, %s, %s, 'image/png', 8, 8, 1, %s)
            """,
            (sample_id, dataset_id, f"file:///tmp/{filename}", filename, str(sample_id)),
        )
    insert_annotation(database_url, dataset_id, sample_id)
    return sample_id


def insert_annotation(database_url: str, dataset_id: uuid.UUID, sample_id: uuid.UUID) -> None:
    with psycopg.connect(database_url) as connection:
        connection.execute(
            """
            INSERT INTO annotations (
                sample_id, dataset_id, class_id, class_name,
                bbox_x, bbox_y, bbox_width, bbox_height
            )
            VALUES (%s, %s, 0, 'cup', 0.1, 0.1, 0.2, 0.2)
            """,
            (sample_id, dataset_id),
        )
