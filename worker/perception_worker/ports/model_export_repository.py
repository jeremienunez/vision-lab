"""Model export repository port used by the worker app."""

from typing import Protocol

from perception_worker.contracts.model_export import ModelExportPayload
from perception_worker.domain.model_export import ModelExportResult


class ModelExportRepository(Protocol):
    def lease_next(self) -> ModelExportPayload | None:
        """Move the oldest queued export to running and return it."""
        ...

    def mark_succeeded(self, job: ModelExportPayload, result: ModelExportResult) -> None:
        """Persist the artifact and publish its benchmark in the model registry."""
        ...

    def mark_failed(self, export_id: str, error_message: str) -> None:
        """Persist a failed export with a readable error."""
        ...
