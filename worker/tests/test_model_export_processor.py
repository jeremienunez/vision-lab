import pytest

from perception_worker.app.process_model_export import ModelExportProcessor
from perception_worker.contracts.model_export import ModelExportPayload
from perception_worker.domain.model_export import ModelExportError, ModelExportResult

JOB = ModelExportPayload(
    export_id="export_001",
    model_id="model_001",
    dataset_version_id="dsv_001",
    artifact_uri="file:///missing.pt",
    format="onnx",
    precision="fp32",
)


class RecordingExportRepository:
    def __init__(self, job: ModelExportPayload | None) -> None:
        self._job = job
        self.failures: list[tuple[str, str]] = []

    def lease_next(self) -> ModelExportPayload | None:
        return self._job

    def mark_succeeded(self, job: ModelExportPayload, result: ModelExportResult) -> None:
        raise AssertionError("a failing export must not succeed")

    def mark_failed(self, export_id: str, error_message: str) -> None:
        self.failures.append((export_id, error_message))


class FailingExporter:
    def __init__(self, error: Exception) -> None:
        self._error = error

    def export(self, job: ModelExportPayload) -> ModelExportResult:
        raise self._error


def test_processor_reports_an_empty_queue() -> None:
    repository = RecordingExportRepository(job=None)

    assert not ModelExportProcessor(repository, FailingExporter(AssertionError())).run_once()


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (ModelExportError("model artifact not found"), "model artifact not found"),
        (MemoryError(), "MemoryError"),
    ],
)
def test_processor_persists_a_readable_failure(error: Exception, message: str) -> None:
    repository = RecordingExportRepository(job=JOB)

    with pytest.raises(type(error)):
        ModelExportProcessor(repository, FailingExporter(error)).run_once()

    assert repository.failures == [("export_001", message)]
