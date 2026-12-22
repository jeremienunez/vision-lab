"""Model export strategy port."""

from typing import Protocol

from perception_worker.contracts.model_export import ModelExportPayload
from perception_worker.domain.model_export import ModelExportResult


class ModelExporter(Protocol):
    def export(self, job: ModelExportPayload) -> ModelExportResult:
        """Convert a registered model and return the artifact with its benchmark."""
        ...
