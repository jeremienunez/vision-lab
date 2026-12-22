"""Domain records for exported model artifacts."""

from dataclasses import dataclass

from perception_worker.contracts.mobile_benchmark import MobileBenchmarkSummary


class ModelExportError(ValueError):
    """An export that cannot be produced, with a message meant for the model registry."""


@dataclass(frozen=True)
class ModelExportResult:
    artifact_uri: str
    benchmark: MobileBenchmarkSummary
