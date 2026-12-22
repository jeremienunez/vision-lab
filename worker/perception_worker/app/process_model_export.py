"""Application service for processing one queued model export."""

from perception_worker.domain.failure import readable_error
from perception_worker.ports.model_export_repository import ModelExportRepository
from perception_worker.ports.model_exporter import ModelExporter


class ModelExportProcessor:
    def __init__(self, export_repository: ModelExportRepository, exporter: ModelExporter) -> None:
        self._export_repository = export_repository
        self._exporter = exporter

    def run_once(self) -> bool:
        job = self._export_repository.lease_next()
        if job is None:
            return False

        try:
            result = self._exporter.export(job)
        except Exception as error:
            self._export_repository.mark_failed(job.export_id, readable_error(error))
            raise

        self._export_repository.mark_succeeded(job, result)
        return True
