import uuid
from typing import Any

import psycopg
import pytest
from postgres_schema import required_test_database_url
from psycopg.types.json import Jsonb

from perception_worker.adapters.db.postgres_model_export_repository import (
    PostgresModelExportRepository,
)
from perception_worker.contracts.mobile_benchmark import MobileBenchmarkSummary
from perception_worker.domain.model_export import ModelExportResult


@pytest.fixture()
def database_url() -> str:
    value = required_test_database_url()
    with psycopg.connect(value) as connection:
        connection.execute(
            """
            UPDATE model_exports
            SET status = 'failed', error_message = 'closed by worker tests'
            WHERE status = 'queued'
            """
        )
    return value


def test_repository_leases_once_and_publishes_the_benchmark(database_url: str) -> None:
    model_id, export_id = insert_queued_export(database_url)
    repository = PostgresModelExportRepository(database_url=database_url, worker_id="worker-test")

    job = repository.lease_next()

    assert job is not None
    assert (job.export_id, job.model_id) == (str(export_id), str(model_id))
    assert (job.format, job.precision) == ("onnx", "fp16")
    assert job.artifact_uri == "file:///tmp/model.pt"
    assert repository.lease_next() is None
    assert read_export(database_url, export_id)[0] == "running"

    repository.mark_succeeded(
        job,
        ModelExportResult(artifact_uri="file:///tmp/model-fp16.onnx", benchmark=benchmark()),
    )

    status, artifact_uri, error_message, summary = read_export(database_url, export_id)
    assert (status, artifact_uri, error_message) == (
        "succeeded",
        "file:///tmp/model-fp16.onnx",
        None,
    )
    assert summary["compression_method"] == "fp16_conversion"
    with psycopg.connect(database_url) as connection:
        row = connection.execute(
            "SELECT metrics_summary FROM models WHERE id = %s", (model_id,)
        ).fetchone()
    assert row is not None
    assert row[0]["mAP50"] == 0.5
    assert row[0]["onnx_fp16.artifact_size_mb"] == 5.2


def test_repository_persists_failures(database_url: str) -> None:
    _model_id, export_id = insert_queued_export(database_url)
    repository = PostgresModelExportRepository(database_url=database_url, worker_id="worker-test")
    job = repository.lease_next()
    assert job is not None

    repository.mark_failed(job.export_id, "model artifact not found")

    assert read_export(database_url, export_id)[:3] == (
        "failed",
        None,
        "model artifact not found",
    )


def benchmark() -> MobileBenchmarkSummary:
    return MobileBenchmarkSummary(
        export_format="onnx",
        precision="fp16",
        compression_method="fp16_conversion",
        quantization_mode="float16",
        export_runtime="onnxruntime-test",
        benchmark_device="worker-host-test",
        input_shape="1x3x64x64",
        iterations=1,
        artifact_size_mb=5.2,
        load_time_ms=1.0,
        cold_latency_ms=1.0,
        warm_latency_p50_ms=1.0,
        warm_latency_p95_ms=1.0,
    )


def read_export(database_url: str, export_id: uuid.UUID) -> tuple[Any, ...]:
    with psycopg.connect(database_url) as connection:
        row = connection.execute(
            """
            SELECT status, artifact_uri, error_message, benchmark_summary
            FROM model_exports
            WHERE id = %s
            """,
            (export_id,),
        ).fetchone()
    assert row is not None
    return row


def insert_queued_export(database_url: str) -> tuple[uuid.UUID, uuid.UUID]:
    dataset_id, version_id, job_id, model_id, export_id = (uuid.uuid4() for _ in range(5))
    with psycopg.connect(database_url) as connection:
        connection.execute(
            """
            INSERT INTO datasets (id, name, task_type, classes)
            VALUES (%s, %s, 'object_detection', %s)
            """,
            (dataset_id, f"export-{dataset_id}", Jsonb(["cup"])),
        )
        connection.execute(
            """
            INSERT INTO dataset_versions (
                id, dataset_id, version_name, sample_count, annotation_count, classes_snapshot
            )
            VALUES (%s, %s, 'v1', 0, 0, %s)
            """,
            (version_id, dataset_id, Jsonb(["cup"])),
        )
        connection.execute(
            """
            INSERT INTO training_jobs (id, dataset_version_id, model_family, status)
            VALUES (%s, %s, 'yolo_finetune', 'succeeded')
            """,
            (job_id, version_id),
        )
        connection.execute(
            """
            INSERT INTO models (
                id, name, version, training_job_id, dataset_version_id,
                model_family, artifact_uri, metrics_summary
            )
            VALUES (%s, %s, 'v1', %s, %s, 'yolo_finetune', 'file:///tmp/model.pt', %s)
            """,
            (model_id, f"export-{model_id}", job_id, version_id, Jsonb({"mAP50": 0.5})),
        )
        connection.execute(
            """
            INSERT INTO model_exports (id, model_id, format, precision)
            VALUES (%s, %s, 'onnx', 'fp16')
            """,
            (export_id, model_id),
        )
    return model_id, export_id
