"""PostgreSQL model export queue consumed by the worker."""

import uuid

import psycopg
from psycopg.types.json import Jsonb

from perception_worker.contracts.model_export import ModelExportPayload
from perception_worker.domain.model_export import ModelExportResult


class PostgresModelExportRepository:
    def __init__(self, database_url: str, worker_id: str) -> None:
        self._database_url = database_url
        self._worker_id = worker_id

    def lease_next(self) -> ModelExportPayload | None:
        with psycopg.connect(self._database_url) as connection:
            row = connection.execute(
                """
                UPDATE model_exports exports
                SET status = 'running', locked_by = %s
                FROM models
                WHERE models.id = exports.model_id
                  AND exports.id = (
                    SELECT id
                    FROM model_exports
                    WHERE status = 'queued'
                    ORDER BY created_at ASC, id ASC
                    LIMIT 1
                    FOR UPDATE SKIP LOCKED
                  )
                RETURNING exports.id, models.id, models.dataset_version_id,
                          models.artifact_uri, exports.format, exports.precision
                """,
                (self._worker_id,),
            ).fetchone()

        if row is None:
            return None

        return ModelExportPayload(
            export_id=str(row[0]),
            model_id=str(row[1]),
            dataset_version_id=str(row[2]),
            artifact_uri=row[3],
            format=row[4],
            precision=row[5],
        )

    def mark_succeeded(self, job: ModelExportPayload, result: ModelExportResult) -> None:
        with psycopg.connect(self._database_url) as connection:
            with connection.transaction():
                connection.execute(
                    """
                    UPDATE model_exports
                    SET status = 'succeeded',
                        artifact_uri = %s,
                        benchmark_summary = %s,
                        error_message = NULL,
                        finished_at = now()
                    WHERE id = %s
                    """,
                    (
                        result.artifact_uri,
                        Jsonb(result.benchmark.model_dump(exclude_none=True)),
                        uuid.UUID(job.export_id),
                    ),
                )
                connection.execute(
                    """
                    UPDATE models
                    SET metrics_summary = metrics_summary || %s
                    WHERE id = %s
                    """,
                    (
                        Jsonb(
                            result.benchmark.registry_entries(artifact_uri=result.artifact_uri)
                        ),
                        uuid.UUID(job.model_id),
                    ),
                )

    def mark_failed(self, export_id: str, error_message: str) -> None:
        with psycopg.connect(self._database_url) as connection:
            connection.execute(
                """
                UPDATE model_exports
                SET status = 'failed',
                    error_message = %s,
                    finished_at = now()
                WHERE id = %s
                """,
                (error_message, uuid.UUID(export_id)),
            )
